"""Reusable Pillow scene renderer with varied cinematic compositions."""

from __future__ import annotations

import io
import math
import shutil
import subprocess
from pathlib import Path
from typing import Iterator

try:
    from PIL import Image, ImageDraw, ImageFont, ImageOps
except ImportError as exc:  # pragma: no cover - exercised by dependency check
    raise RuntimeError("Pillow diperlukan untuk graphics renderer; jalankan pip install -r requirements.txt") from exc

from ai_shorts_studio.core.models import Scene


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def _rgb(hex_color: str) -> tuple[int, int, int]:
    value = hex_color.lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4)) if len(value) == 6 else (117, 242, 209)


class FrameRenderer:
    def __init__(self, width: int = 1080, height: int = 1920, theme: str = "cinematic-neon"):
        self.width, self.height = width, height
        self.theme = theme
        self.asset_frames: dict[str, list[Path]] = {}
        self.font_small = _font(32)
        self.font_body = _font(48)
        self.font_title = _font(100, True)
        self.font_huge = _font(142, True)

    def _accent(self, scene: Scene) -> tuple[int, int, int]:
        themed = {"warm-film": "#E9A86C", "monochrome": "#E0E4EA", "ocean": "#57C7D4"}
        return _rgb(themed.get(self.theme, scene.accent))

    def _background(self, scene: Scene, progress: float) -> Image.Image:
        base_color = {"warm-film": (24, 13, 14), "monochrome": (14, 17, 22), "ocean": (5, 19, 31)}.get(self.theme, (8, 12, 29))
        base = Image.new("RGB", (self.width, self.height), base_color)
        draw = ImageDraw.Draw(base)
        accent = self._accent(scene)
        # Banded gradient is much cheaper than per-pixel noise on hosted runners.
        for y in range(0, self.height, 32):
            ratio = y / self.height
            col = tuple(min(255, int(base_color[i] + c * (0.20 + 0.34 * ratio))) for i, c in enumerate(accent))
            draw.rectangle((0, y, self.width, y + 33), fill=col)
        overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
        od = ImageDraw.Draw(overlay)
        shift = int(progress * self.width * 0.35)
        od.ellipse((self.width - 500 + shift, -300, self.width + 350 + shift, 550), fill=accent + (65,))
        od.ellipse((-500 - shift, self.height - 750, 350 - shift, self.height + 120), fill=(255, 255, 255, 18))
        for index in range(7):
            x = ((index * 221 + shift) % (self.width + 300)) - 150
            od.line((x, 0, x - 400, self.height), fill=accent + (22,), width=4)
        return Image.alpha_composite(base.convert("RGBA"), overlay)

    def prepare_video_assets(self, scenes: list[Scene], work_dir: Path, ffmpeg_bin: str = "ffmpeg", fps: int = 24) -> None:
        executable = ffmpeg_bin if Path(ffmpeg_bin).exists() else shutil.which(ffmpeg_bin)
        for scene in scenes:
            if scene.kind != "video" or not scene.asset_path or not Path(scene.asset_path).exists():
                continue
            if not executable:
                raise RuntimeError("FFmpeg diperlukan untuk mengekstrak background video")
            source = Path(scene.asset_path)
            frame_dir = work_dir / "video_frames" / scene.id
            frame_dir.mkdir(parents=True, exist_ok=True)
            for stale in frame_dir.glob("frame_*.jpg"):
                stale.unlink()
            pattern = frame_dir / "frame_%04d.jpg"
            result = subprocess.run([executable, "-y", "-v", "error", "-stream_loop", "-1", "-i", str(source), "-t", str(scene.duration), "-vf",
                                     f"fps={fps},scale={self.width}:{self.height}:force_original_aspect_ratio=increase,crop={self.width}:{self.height}",
                                     "-frames:v", str(max(1, round(scene.duration * fps))), "-threads", "2", "-q:v", "4", str(pattern)],
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            if result.returncode:
                raise RuntimeError(f"Gagal menyiapkan video background {source}: {result.stderr[-600:]}")
            frames = sorted(frame_dir.glob("frame_*.jpg"))
            if not frames:
                raise RuntimeError(f"Video background tidak menghasilkan frame: {source}")
            self.asset_frames[scene.id] = frames
            self.asset_frames[str(source)] = frames

    def _background_asset(self, base: Image.Image, scene: Scene, progress: float) -> Image.Image:
        if not scene.asset_path or not Path(scene.asset_path).exists():
            return base
        try:
            frames = self.asset_frames.get(scene.id) or self.asset_frames.get(str(Path(scene.asset_path)))
            source = frames[min(len(frames) - 1, int(progress * len(frames)))] if frames else Path(scene.asset_path)
            asset = Image.open(source).convert("RGB")
            asset = ImageOps.fit(asset, (self.width, self.height), method=Image.Resampling.LANCZOS,
                                 centering=(0.45 + 0.1 * progress, 0.5))
            asset = asset.convert("RGBA")
            dark = Image.new("RGBA", asset.size, (0, 0, 0, 125))
            return Image.alpha_composite(asset, dark)
        except (OSError, ValueError) as exc:
            raise ValueError(f"Asset tidak dapat dibaca: {scene.asset_path}: {exc}") from exc

    def _wrap(self, draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_width: int) -> str:
        words = text.split()
        lines: list[str] = []
        current = ""
        for word in words:
            candidate = f"{current} {word}".strip()
            if draw.textbbox((0, 0), candidate, font=font)[2] <= max_width or not current:
                current = candidate
            else:
                lines.append(current)
                current = word
        if current:
            lines.append(current)
        return "\n".join(lines)

    def _draw_chrome(self, draw: ImageDraw.ImageDraw, scene: Scene, progress: float, index: int, total: int) -> None:
        accent = self._accent(scene)
        draw.text((78, 72), "AI SHORTS STUDIO", font=self.font_small, fill=(213, 224, 239), spacing=4)
        draw.text((self.width - 180, 72), f"{index:02d}/{total:02d}", font=self.font_small, fill=accent)
        draw.rounded_rectangle((78, self.height - 110, self.width - 78, self.height - 96), radius=7, fill=(80, 92, 115))
        draw.rounded_rectangle((78, self.height - 110, 78 + int((self.width - 156) * progress), self.height - 96), radius=7, fill=accent)

    def render_frame(self, scene: Scene, progress: float, index: int, total: int) -> Image.Image:
        image = self._background(scene, progress)
        image = self._background_asset(image, scene, progress)
        draw = ImageDraw.Draw(image)
        accent = self._accent(scene)
        text = self._wrap(draw, scene.text, self.font_title if scene.layout in {"hero", "cta"} else self.font_body, self.width - 180)
        bbox = draw.multiline_textbbox((0, 0), text, font=self.font_title if scene.layout in {"hero", "cta"} else self.font_body, spacing=18)
        text_h = bbox[3] - bbox[1]
        if scene.layout == "hero":
            offset = int((1 - min(1.0, progress * 1.8)) * 100) if scene.animation == "slide-left" else int(math.sin(progress * math.pi) * -28)
            xy = (86 + offset, (self.height - text_h) // 2 - 20)
            draw.multiline_text(xy, text, font=self.font_title, fill=(250, 252, 255), spacing=18, stroke_width=2, stroke_fill=(0, 0, 0))
            draw.line((86, xy[1] + text_h + 42, 330 + int(progress * 240), xy[1] + text_h + 42), fill=accent, width=10)
        elif scene.layout == "split":
            draw.rounded_rectangle((70, 490, self.width - 70, 1370), radius=38, fill=(8, 15, 34, 172), outline=accent, width=3)
            xy = (108, 600 + int((1 - progress) * 80 if scene.animation == "slide-left" else 0))
            draw.multiline_text(xy, text, font=self.font_body, fill=(250, 252, 255), spacing=18)
            draw.ellipse((720, 1040, 910, 1230), fill=accent, outline=(255, 255, 255), width=6)
            draw.ellipse((780, 960, 970, 1150), outline=(255, 255, 255), width=5)
            draw.line((815, 1090, 910, 1010), fill=(255, 255, 255), width=8)
        elif scene.layout == "chart":
            draw.multiline_text((80, 420), text, font=self.font_body, fill=(250, 252, 255), spacing=16)
            items = scene.data.get("items", [])
            if items:
                maximum = max(float(item["value"]) for item in items) or 1
                for n, item in enumerate(items[:4]):
                    y = 1000 + n * 130
                    length = int(760 * float(item["value"]) / maximum * min(1, progress * 2))
                    draw.rounded_rectangle((110, y, 110 + max(2, length), y + 30), radius=10, fill=accent)
                    draw.text((110, y + 40), f'{item["label"]}: {item["value"]} {scene.data.get("unit", "")}', font=self.font_small, fill="white")
            else:
                # Text emphasis carries the message when no sourced data is supplied.
                draw.line((80, 1000, 80 + int(850 * progress), 1000), fill=accent, width=12)
        elif scene.layout == "quote":
            draw.text((90, 470), "\"", font=self.font_huge, fill=accent)
            draw.multiline_text((110, 700), text, font=self.font_body, fill=(250, 252, 255), spacing=24)
            draw.line((110, 1350, 520 + int(progress * 220), 1350), fill=accent, width=8)
        else:  # CTA
            xy = (90, 630 + int((1 - progress) * 50))
            draw.multiline_text(xy, text, font=self.font_title, fill=(250, 252, 255), spacing=18)
            draw.rounded_rectangle((90, 1280, 680, 1410), radius=28, fill=accent)
            draw.text((140, 1316), "SIMPAN & BAGIKAN", font=_font(36, True), fill=(8, 12, 29))
        # Camera transforms apply to the composition before readable subtitles/chrome.
        if scene.animation in {"zoom", "scale"}:
            factor = 1 + 0.035 * progress
            enlarged = image.resize((int(self.width * factor), int(self.height * factor)), Image.Resampling.BILINEAR)
            left = (enlarged.width - self.width) // 2
            top = (enlarged.height - self.height) // 2
            image = enlarged.crop((left, top, left + self.width, top + self.height))
            draw = ImageDraw.Draw(image)
        self._draw_chrome(draw, scene, progress, index, total)
        # Scene-local subtitle treatment remains readable even when a user disables SRT burn-in.
        cue_text = scene.subtitle or scene.text
        if "subtitle_cues" in scene.data:
            local_time = progress * scene.duration
            cue_text = next((c["text"] for c in scene.data["subtitle_cues"] if c["start"] <= local_time < c["end"]), "")
        if not cue_text:
            return image.convert("RGB")
        subtitle = self._wrap(draw, cue_text, self.font_small, self.width - 240)
        sb = draw.multiline_textbbox((0, 0), subtitle, font=self.font_small, spacing=8)
        sw, sh = sb[2] - sb[0], sb[3] - sb[1]
        sx = (self.width - sw) // 2
        alpha = max(40, min(255, int(255 * min(1, progress * 8))))
        sy = self.height - 300 - sh + int((1 - min(1, progress * 8)) * 18)
        draw.rounded_rectangle((sx - 28, sy - 18, sx + sw + 28, sy + sh + 18), radius=18,
                               fill=(0, 0, 0, int(alpha * 0.65)))
        draw.multiline_text((sx, sy), subtitle, font=self.font_small, fill=(255, 255, 255, alpha), align="center", spacing=8)
        return image.convert("RGB")

    def frames(self, scene: Scene, fps: int, scene_index: int, total_scenes: int) -> Iterator[bytes]:
        frame_count = max(1, int(round(scene.duration * fps)))
        for frame_index in range(frame_count):
            progress = frame_index / max(1, frame_count - 1)
            frame = self.render_frame(scene, progress, scene_index, total_scenes)
            output = io.BytesIO()
            frame.save(output, format="JPEG", quality=84, optimize=False)
            yield output.getvalue()
