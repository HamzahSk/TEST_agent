"""Small, testable FFmpeg boundary used by the rendering stage."""

from __future__ import annotations

import logging
import shutil
import subprocess
from pathlib import Path
from typing import Iterable

from ai_shorts_studio.core.errors import DependencyError, StudioError
from ai_shorts_studio.core.models import Scene
from ai_shorts_studio.graphics.scene_renderer import FrameRenderer

LOGGER = logging.getLogger("ai_shorts_studio.rendering")


def _executable(name: str) -> str | None:
    return name if Path(name).exists() else shutil.which(name)


class FFmpegRunner:
    def __init__(self, ffmpeg_bin: str = "ffmpeg", fps: int = 24, width: int = 1080, height: int = 1920,
                 crf: int = 21, bitrate: str = "6M", log_dir: Path | None = None):
        self.ffmpeg = _executable(ffmpeg_bin)
        self.fps, self.width, self.height, self.crf, self.bitrate = fps, width, height, crf, bitrate
        self.log_dir = log_dir
        if not self.ffmpeg:
            raise DependencyError("FFmpeg tidak ditemukan. Install ffmpeg dan pastikan ada di PATH.")
        if log_dir:
            log_dir.mkdir(parents=True, exist_ok=True)

    def _run(self, command: list[str], log_name: str) -> subprocess.CompletedProcess[str]:
        LOGGER.debug("FFmpeg command: %s", " ".join(command))
        result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if self.log_dir:
            (self.log_dir / f"{log_name}.stderr.log").write_text(result.stderr, encoding="utf-8")
        if result.returncode:
            raise StudioError(f"FFmpeg gagal ({log_name}): {result.stderr[-1600:]}")
        return result

    def render_scene(self, scene: Scene, renderer: FrameRenderer, destination: Path, scene_index: int, total_scenes: int, previous: Scene | None = None) -> Path:
        destination.parent.mkdir(parents=True, exist_ok=True)
        fade_out = max(0, scene.duration - 0.25)
        command = [self.ffmpeg, "-y", "-loglevel", "error", "-f", "image2pipe", "-vcodec", "mjpeg", "-framerate", str(self.fps),
                   "-i", "-", "-an", "-vf", f"scale={self.width}:{self.height}:force_original_aspect_ratio=decrease,pad={self.width}:{self.height}:(ow-iw)/2:(oh-ih)/2",
                   "-c:v", "libx264", "-preset", "veryfast", "-threads", "2", "-tune", "stillimage", "-crf", str(self.crf),
                   "-b:v", self.bitrate, "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(destination)]
        LOGGER.info("Rendering %s (%.1fs)", scene.id, scene.duration)
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            assert process.stdin is not None
            import io
            from PIL import Image
            tail = renderer.render_frame(previous, 1, scene_index - 1, total_scenes) if previous else None
            overlap = min(0.35, scene.duration / 3)
            for n, frame in enumerate(renderer.frames(scene, self.fps, scene_index, total_scenes)):
                if tail is not None and n / self.fps < overlap and scene.transition != "cut":
                    current = Image.open(io.BytesIO(frame)).convert("RGB")
                    ratio = (n + 1) / (overlap * self.fps)
                    if scene.transition == "wipe":
                        mixed = tail.copy()
                        edge = int(self.width * min(1, ratio))
                        mixed.paste(current.crop((0, 0, edge, self.height)), (0, 0))
                    else:
                        mixed = Image.blend(tail, current, min(1, ratio))
                    buffer = io.BytesIO()
                    mixed.save(buffer, format="JPEG", quality=84)
                    frame = buffer.getvalue()
                process.stdin.write(frame)
            process.stdin.close()
            stderr = process.stderr.read().decode(errors="replace") if process.stderr else ""
            return_code = process.wait()
        except (BrokenPipeError, OSError) as exc:
            try:
                if process.stdin and not process.stdin.closed:
                    process.stdin.close()
                stderr = process.stderr.read().decode(errors="replace") if process.stderr else ""
                process.wait(timeout=5)
            except (OSError, subprocess.SubprocessError):
                process.kill()
                stderr = "FFmpeg berhenti sebelum menerima seluruh frame"
            if self.log_dir:
                (self.log_dir / f"{scene.id}.stderr.log").write_text(stderr, encoding="utf-8")
            raise StudioError(f"Gagal mengirim frame untuk {scene.id}: {exc}; {stderr[-1200:]}") from exc
        if self.log_dir:
            (self.log_dir / f"{scene.id}.stderr.log").write_text(stderr, encoding="utf-8")
        if return_code:
            raise StudioError(f"FFmpeg gagal merender {scene.id}: {stderr[-1200:]}")
        return destination

    def render(self, scenes: list[Scene], renderer: FrameRenderer, audio_path: Path, destination: Path, work_dir: Path,
               duration: float) -> Path:
        scene_dir = work_dir / "scene_videos"
        scene_dir.mkdir(parents=True, exist_ok=True)
        videos: list[Path] = []
        for index, scene in enumerate(scenes, 1):
            videos.append(self.render_scene(scene, renderer, scene_dir / f"{scene.id}.mp4", index, len(scenes), scenes[index - 2] if index > 1 else None))
        concat = work_dir / "scenes.concat.txt"
        concat.write_text("\n".join(f"file '{path.resolve().as_posix().replace(chr(39), chr(39)+chr(92)+chr(39)+chr(39))}'" for path in videos) + "\n", encoding="utf-8")
        destination.parent.mkdir(parents=True, exist_ok=True)
        command = [self.ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(concat), "-i", str(audio_path),
                   "-map", "0:v:0", "-map", "1:a:0", "-t", f"{duration:.3f}", "-c:v", "copy",
                   "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2", "-af", "apad",
                   "-movflags", "+faststart", str(destination)]
        self._run(command, "final")
        return destination
