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
    index = 0
    for scene in scenes:
        cues = scene.data.get("subtitle_cues", [{"start": 0, "end": scene.duration, "text": scene.subtitle or scene.text}])
        for cue in cues:
            index += 1
            subtitle = "\n".join(textwrap.wrap(cue["text"], width=34))
            lines += [str(index), f"{_stamp(start + cue['start'])} --> {_stamp(start + cue['end'])}", subtitle, ""]
        start += scene.duration
    path.write_text("\n".join(lines), encoding="utf-8")


def segment_cues(scene: Scene, spoken_duration: float) -> None:
    """Word-weighted short phrases within measured speech, excluding padded silence."""
    words = (scene.subtitle or scene.text).split()
    weights = [max(1, len(w)) for w in words]
    total = sum(weights) or 1
    elapsed = 0.0
    cues = []
    for offset in range(0, len(words), 7):
        end = elapsed + spoken_duration * sum(weights[offset:offset + 7]) / total
        cues.append({"start": elapsed, "end": min(scene.duration, end), "text": " ".join(words[offset:offset + 7])})
        elapsed = end
    scene.data["subtitle_cues"] = cues


def refine_whisper(audio: Path, scenes: list[Scene], model_name: str) -> None:
    """Explicit opt-in; model installation/download is the operator's responsibility."""
    import whisper
    result = whisper.load_model(model_name).transcribe(str(audio), language="id", fp16=False)
    start = 0.0
    for scene in scenes:
        cues = []
        for segment in result["segments"]:
            left, right = max(start, segment["start"]), min(start + scene.duration, segment["end"])
            if right > left:
                cues.append({"start": left - start, "end": right - start, "text": segment["text"].strip()})
        if cues:
            scene.data["subtitle_cues"] = cues
        start += scene.duration
