"""Validated project configuration."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .errors import StudioError


@dataclass
class StudioConfig:
    width: int = 1080
    height: int = 1920
    fps: int = 24
    duration: float = 45.0
    visual_theme: str = "cinematic-neon"
    whisper_model: str | None = None
    voice: str = "id"
    ffmpeg_bin: str = "ffmpeg"
    ffprobe_bin: str = "ffprobe"
    bitrate: str = "6M"
    crf: int = 21
    piper_model: Path | None = None
    pexels_api_key: str | None = None
    collect_remote_assets: bool = False
    max_asset_bytes: int = 30_000_000
    extra: dict = field(default_factory=dict)

    def validate(self) -> None:
        if (self.width, self.height) != (1080, 1920):
            raise StudioError("Output must use the required 1080x1920 vertical canvas")
        if not 30 <= self.duration <= 60:
            raise StudioError("Duration must be between 30 and 60 seconds")
        if self.fps < 8 or self.fps > 30:
            raise StudioError("FPS must be between 8 and 30 for predictable runner cost")
        if not 0 <= self.crf <= 51:
            raise StudioError("CRF must be between 0 and 51")
