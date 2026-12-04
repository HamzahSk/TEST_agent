"""Subtitle timing and SRT writing."""

from __future__ import annotations

from pathlib import Path
import textwrap

from ai_shorts_studio.core.models import Scene


def _stamp(seconds: float) -> str:
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_srt(scenes: list[Scene], path: Path) -> None:
    lines: list[str] = []
    start = 0.0
    for index, scene in enumerate(scenes, 1):
        end = start + scene.duration
        subtitle = "\n".join(textwrap.wrap(scene.subtitle or scene.text, width=34, break_long_words=False,
                                            break_on_hyphens=False))
        lines += [str(index), f"{_stamp(start)} --> {_stamp(end)}", subtitle, ""]
        start = end
    path.write_text("\n".join(lines), encoding="utf-8")
