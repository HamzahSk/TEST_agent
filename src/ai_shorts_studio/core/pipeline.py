"""Orchestrates independent stages with durable intermediate artifacts."""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, TypeVar

from ai_shorts_studio.assets.manager import AssetManager
from ai_shorts_studio.audio.mixer import mix_audio
from ai_shorts_studio.audio.tts import VoiceGenerator
from ai_shorts_studio.content.providers import ScriptProvider
from ai_shorts_studio.content.scene_planner import ScenePlanner, load_scenes
from ai_shorts_studio.core.config import StudioConfig
from ai_shorts_studio.core.errors import StageError
from ai_shorts_studio.core.logging import configure_logging
from ai_shorts_studio.core.models import AudioPlan, ProjectPaths, Scene, Script
from ai_shorts_studio.graphics.scene_renderer import FrameRenderer
from ai_shorts_studio.quality.validator import QualityReport, validate_video
from ai_shorts_studio.rendering.ffmpeg import FFmpegRunner

LOGGER = logging.getLogger("ai_shorts_studio.pipeline")
T = TypeVar("T")


@dataclass
class PipelineResult:
    output_video: Path
    script: Script
    scenes: list[Scene]
    audio: AudioPlan
    quality: QualityReport


class PipelineRunner:
    def __init__(self, config: StudioConfig, paths: ProjectPaths, provider: ScriptProvider, verbose: bool = False):
        self.config, self.paths, self.provider = config, paths, provider
        configure_logging(paths.logs, verbose=verbose)

    def _stage(self, name: str, function: Callable[[], T]) -> T:
        LOGGER.info("Stage %s dimulai", name)
        try:
            value = function()
        except Exception as exc:
            LOGGER.exception("Stage %s gagal", name)
            raise StageError(name, str(exc), exc) from exc
        LOGGER.info("Stage %s selesai", name)
        return value

    def run(self, topic: str, script_text: str | None = None, supplied_narration: Path | None = None, scenes_file: Path | None = None) -> PipelineResult:
        self.config.validate()
        script = self._stage("script_generation", lambda: self.provider.generate(topic, self.config.duration, script_text))
        (self.paths.work / "script.json").write_text(json.dumps(script.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        planner = ScenePlanner()
        scenes = self._stage("scene_planning", lambda: load_scenes(scenes_file, self.config.duration) if scenes_file else planner.plan(script, self.config.duration, self.paths.work / "scenes.json"))

        # Quantize cumulative boundaries, avoiding drift across many short scenes.
        elapsed = 0.0
        boundary = 0
        for scene in scenes:
            elapsed += scene.duration
            next_boundary = round(elapsed * self.config.fps)
            if next_boundary <= boundary:
                raise StageError("scene_planning", "Scene lebih pendek dari satu frame")
            scene.duration = (next_boundary - boundary) / self.config.fps
            boundary = next_boundary

        def collect():
            manager = AssetManager(self.paths.assets, self.config.max_asset_bytes)
            records = manager.collect(topic, enabled=self.config.collect_remote_assets, pexels_api_key=self.config.pexels_api_key)
            eligible = {kind: [r for r in records if r.kind == kind and Path(r.path).exists()]
                        for kind in ("image", "video")}
            # Use explicit visual hints; otherwise the generated abstract scene design stays intact.
            for kind, assets in eligible.items():
                for scene, record in zip((s for s in scenes if s.kind == kind and not s.asset_path), assets):
                    scene.asset_path = record.path
            return records
        self._stage("asset_collection", collect)
        (self.paths.work / "scenes.json").write_text(json.dumps([s.to_dict() for s in scenes], ensure_ascii=False, indent=2), encoding="utf-8")
        for scene in scenes:
            if scene.asset_path and not Path(scene.asset_path).exists():
                raise StageError("asset_collection", f"Asset hilang: {scene.asset_path}")

        voice = VoiceGenerator(self.paths.audio, piper_model=self.config.piper_model, voice=self.config.voice, ffmpeg_bin=self.config.ffmpeg_bin)
        audio = self._stage("voice_generation", lambda: voice.generate(script, scenes, self.config.duration, supplied_narration, self.config.whisper_model))
        (self.paths.work / "scenes.json").write_text(json.dumps([s.to_dict() for s in scenes], ensure_ascii=False, indent=2), encoding="utf-8")
        mixed_audio = self._stage("audio_mixing", lambda: mix_audio(audio, scenes, self.paths.audio, self.config.ffmpeg_bin))
        audio = AudioPlan(mixed_audio, audio.music_path, audio.subtitles_path, audio.duration, audio.provider)
        (self.paths.work / "audio_plan.json").write_text(json.dumps({"narration": str(audio.narration_path), "music": str(audio.music_path),
                                                                      "subtitles": str(audio.subtitles_path), "provider": audio.provider}, indent=2), encoding="utf-8")

        renderer = FrameRenderer(self.config.width, self.config.height, self.config.visual_theme)
        self._stage("graphics_asset_preparation", lambda: renderer.prepare_video_assets(scenes, self.paths.work, self.config.ffmpeg_bin, self.config.fps))
        (self.paths.work / "graphics_manifest.json").write_text(json.dumps({"engine": "Pillow", "fps": self.config.fps,
                                                                                "canvas": [self.config.width, self.config.height],
                                                                                "scene_count": len(scenes)}, indent=2), encoding="utf-8")
        self._stage("graphics_composition", lambda: renderer)
        output = self.paths.output / f"short_{re.sub(r'[^a-z0-9_-]+', '_', topic.lower())[:48] or 'video'}.mp4"
        ffmpeg = self._stage("ffmpeg_rendering", lambda: FFmpegRunner(self.config.ffmpeg_bin, self.config.fps, self.config.width,
                                                                         self.config.height, self.config.crf, self.config.bitrate, self.paths.logs))
        self._stage("ffmpeg_rendering_frames", lambda: ffmpeg.render(scenes, renderer, audio.narration_path, output,
                                                                       self.paths.work, self.config.duration))
        quality = self._stage("quality_validation", lambda: validate_video(output, self.config.duration, self.config.ffprobe_bin,
                                                                             scenes, self.paths.work / "quality_report.json",
                                                                             self.config.ffmpeg_bin))
        if not quality.passed:
            raise StageError("quality_validation", "; ".join(quality.errors))
        return PipelineResult(output, script, scenes, audio, quality)
