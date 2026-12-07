"""Turn a script into varied, JSON-serializable scene configurations."""

from __future__ import annotations

import json
from pathlib import Path

from ai_shorts_studio.core.models import Scene, Script


class ScenePlanner:
    layouts = ["hero", "split", "chart", "quote", "cta"]
    animations = ["zoom", "slide-left", "bars", "parallax", "scale"]
    accents = ["#75F2D1", "#FFCC66", "#FF6B8A", "#A78BFA", "#56B4FF"]

    def plan(self, script: Script, total_duration: float, output_path: Path | None = None) -> list[Scene]:
        segments = script.segments[:]
        weights = [max(1, len(s.text.split())) for s in segments]
        min_duration = 4.0
        available = total_duration - min_duration * len(segments)
        if available < 0:
            min_duration = total_duration / len(segments)
            available = 0
        weight_sum = sum(weights)
        durations = [min_duration + available * w / weight_sum for w in weights]
        # Correct floating point drift on the final scene.
        durations[-1] += total_duration - sum(durations)
        scenes: list[Scene] = []
        for idx, (segment, duration) in enumerate(zip(segments, durations)):
            kind = (segment.visual_hint or self.layouts[idx % len(self.layouts)]).lower()
            if kind not in {"title", "abstract", "statistic", "quote", "cta", "image", "video", "chart"}:
                kind = self.layouts[idx % len(self.layouts)]
            layout = self.layouts[idx % len(self.layouts)]
            if idx == 0:
                kind, layout = "title", "hero"
            elif idx == len(segments) - 1:
                kind, layout = "cta", "cta"
            scene = Scene(
                id=f"scene_{idx + 1:02d}", kind=kind, text=segment.text, subtitle=segment.text,
                duration=round(duration, 4), layout=layout, animation=self.animations[idx % len(self.animations)],
                accent=self.accents[idx % len(self.accents)], transition="fade",
                data={"index": idx, "emphasis": segment.emphasis, "topic": script.topic},
            )
            scenes.append(scene)
        if output_path:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(json.dumps([s.to_dict() for s in scenes], ensure_ascii=False, indent=2), encoding="utf-8")
        return scenes


def load_scenes(path: Path, total_duration: float) -> list[Scene]:
    """Load an editable timeline; reject inconsistent timing before spending render CPU."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list) or not data:
        raise ValueError("Scene JSON harus berupa array scene yang tidak kosong")
    scenes = [Scene(**item) for item in data]
    import math
    if len({s.id for s in scenes}) != len(scenes):
        raise ValueError("ID scene harus unik")
    for scene in scenes:
        if not scene.id.replace('_', '').isalnum():
            raise ValueError("ID scene hanya boleh huruf, angka, underscore")
        if not math.isfinite(scene.duration) or scene.duration <= 0 or not scene.text.strip():
            raise ValueError(f"Durasi/teks scene tidak valid: {scene.id}")
        if scene.layout not in ScenePlanner.layouts:
            raise ValueError(f"Layout tidak dikenal: {scene.layout}")
        if scene.animation not in ScenePlanner.animations:
            raise ValueError(f"Animasi tidak dikenal: {scene.animation}")
        if scene.transition not in {"fade", "crossfade", "wipe", "cut"}:
            raise ValueError("Transition: fade, crossfade, wipe, cut")
        items = scene.data.get("items", [])
        if items:
            if len(items) > 4 or not scene.data.get("source"):
                raise ValueError("Grafik membutuhkan maksimal 4 item dan data.source")
            for item in items:
                if not isinstance(item.get("label"), str) or len(item["label"]) > 30 or not isinstance(item.get("value"), (int, float)) or not math.isfinite(item["value"]) or item["value"] < 0:
                    raise ValueError("Item grafik harus memiliki label pendek dan value nonnegatif")
    if abs(sum(s.duration for s in scenes) - total_duration) > 0.01:
        raise ValueError("Total durasi scene JSON harus sama dengan --duration")
    return scenes
