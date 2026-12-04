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
        if len(segments) > 7:
            # Preserve the opening and closing while keeping rendering inexpensive.
            segments = segments[:6] + [segments[-1]]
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
                accent=self.accents[idx % len(self.accents)], transition="fade" if idx == 0 else "crossfade",
                data={"index": idx, "emphasis": segment.emphasis, "topic": script.topic},
            )
            scenes.append(scene)
        if output_path:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(json.dumps([s.to_dict() for s in scenes], ensure_ascii=False, indent=2), encoding="utf-8")
        return scenes
