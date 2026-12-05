"""FFprobe based output validation and report persistence."""

from __future__ import annotations

import json
import logging
import shutil
import subprocess
import textwrap
from dataclasses import asdict, dataclass, field
from pathlib import Path

from ai_shorts_studio.core.errors import DependencyError, StudioError
from ai_shorts_studio.core.models import Scene

LOGGER = logging.getLogger("ai_shorts_studio.quality")


@dataclass
class QualityReport:
    passed: bool
    checks: dict[str, bool] = field(default_factory=dict)
    measurements: dict[str, float | int | str] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")


def _font(size: int = 32):
    try:
        from PIL import ImageFont
        path = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
        return ImageFont.truetype(path, size) if Path(path).exists() else ImageFont.load_default()
    except ImportError:
        return None


def validate_subtitle_overflow(scenes: list[Scene], width: int = 1080, max_ratio: float = 0.88) -> list[str]:
    try:
        from PIL import Image, ImageDraw
        draw = ImageDraw.Draw(Image.new("RGB", (width, 100)))
        font = _font()
        errors: list[str] = []
        for scene in scenes:
            from ai_shorts_studio.graphics.scene_renderer import FrameRenderer
            renderer = FrameRenderer(width=width)
            wrapped = renderer._wrap(draw, scene.subtitle or scene.text, font, width - 240).splitlines()
            if len(wrapped) > 6:
                errors.append(f"Subtitle terlalu tinggi pada {scene.id}: {len(wrapped)} baris")
            for line in wrapped:
                if draw.textbbox((0, 0), line, font=font)[2] > width - 240:
                    errors.append(f"Subtitle terlalu panjang pada {scene.id}: {line[:80]}")
            title_font = renderer.font_title if scene.layout in {"hero", "cta"} else renderer.font_body
            title = renderer._wrap(draw, scene.text, title_font, width - 180)
            bounds = draw.multiline_textbbox((0, 0), title, font=title_font, spacing=18)
            max_height = {"hero": 1100, "cta": 600, "split": 700, "chart": 650, "quote": 600}[scene.layout]
            if bounds[2] > width - 180 or bounds[3] - bounds[1] > max_height:
                errors.append(f"Typography overflow pada {scene.id}; pecah teks menjadi scene lebih pendek")
        return errors
    except ImportError:
        return []


def validate_video(video: Path, expected_duration: float, ffprobe_bin: str = "ffprobe", scenes: list[Scene] | None = None,
                   report_path: Path | None = None, ffmpeg_bin: str = "ffmpeg") -> QualityReport:
    executable = ffprobe_bin if Path(ffprobe_bin).exists() else shutil.which(ffprobe_bin)
    report = QualityReport(passed=False)
    if not video.exists() or video.stat().st_size < 1024:
        report.errors.append(f"File video tidak ada atau terlalu kecil: {video}")
        if report_path: report.save(report_path)
        return report
    if not executable:
        raise DependencyError("FFprobe tidak ditemukan. Install ffmpeg (FFprobe ikut terpasang).")
    result = subprocess.run([executable, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(video)],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if result.returncode:
        report.errors.append(f"FFprobe menolak video: {result.stderr[-800:]}")
        if report_path: report.save(report_path)
        return report
    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError:
        report.errors.append("Output FFprobe bukan JSON valid")
        if report_path: report.save(report_path)
        return report
    streams = data.get("streams", [])
    video_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    measured_duration = float(data.get("format", {}).get("duration", 0) or 0)
    report.measurements.update({"width": int(video_stream.get("width", 0)) if video_stream else 0,
                                "height": int(video_stream.get("height", 0)) if video_stream else 0,
                                "duration": measured_duration,
                                "video_codec": video_stream.get("codec_name", "") if video_stream else "",
                                "audio_codec": audio_stream.get("codec_name", "") if audio_stream else ""})
    report.checks["video_stream"] = video_stream is not None
    report.checks["resolution"] = bool(video_stream and video_stream.get("width") == 1080 and video_stream.get("height") == 1920)
    report.checks["aspect_ratio"] = bool(video_stream and abs((video_stream.get("width", 0) / max(1, video_stream.get("height", 1))) - 9 / 16) < 0.002)
    report.checks["duration"] = 29.95 <= measured_duration <= 60.1 and abs(measured_duration - expected_duration) <= 0.15
    if video_stream:
        from fractions import Fraction
        fps = float(Fraction(video_stream.get("avg_frame_rate", "0/1")))
        report.measurements["fps"] = fps
        report.checks["fps"] = 8 <= fps <= 30
        report.checks["pixel_format"] = video_stream.get("pix_fmt") == "yuv420p"
        report.checks["square_pixels"] = video_stream.get("sample_aspect_ratio", "1:1") == "1:1"
    if audio_stream:
        report.checks["audio_duration"] = abs(float(audio_stream.get("duration", measured_duration)) - expected_duration) <= 0.15
    report.checks["audio_stream"] = audio_stream is not None and audio_stream.get("codec_name") == "aac"
    report.checks["h264"] = bool(video_stream and video_stream.get("codec_name") == "h264")
    decode_executable = ffmpeg_bin if Path(ffmpeg_bin).exists() else shutil.which(ffmpeg_bin)
    if decode_executable:
        decode = subprocess.run([decode_executable, "-v", "error", "-xerror", "-i", str(video), "-f", "null", "-"],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        report.checks["decode_integrity"] = decode.returncode == 0 and not decode.stderr.strip()
        if decode.returncode or decode.stderr.strip():
            report.errors.append(f"Video corruption/decode error: {decode.stderr[-800:]}")
    else:
        report.checks["decode_integrity"] = False
        report.errors.append("FFmpeg tidak ditemukan untuk memeriksa integritas decode")
    if scenes:
        subtitle_errors = validate_subtitle_overflow(scenes)
        report.checks["subtitle_overflow"] = not subtitle_errors
        report.errors.extend(subtitle_errors)
        report.checks["scene_assets"] = all(not s.asset_path or Path(s.asset_path).exists() for s in scenes)
    report.errors.extend(name for name, passed in report.checks.items() if not passed)
    report.passed = not report.errors and all(report.checks.values())
    if report_path:
        report.save(report_path)
    return report
