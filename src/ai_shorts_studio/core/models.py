"""Small serializable models shared between pipeline stages."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class ScriptSegment:
    text: str
    emphasis: str = "normal"
    duration: float | None = None
    visual_hint: str = "abstract"


@dataclass
class Script:
    topic: str
    language: str = "id"
    title: str = ""
    segments: list[ScriptSegment] = field(default_factory=list)
    source: str = "manual"

    @property
    def text(self) -> str:
        return " ".join(s.text.strip() for s in self.segments if s.text.strip())

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Scene:
    id: str
    kind: str
    text: str
    duration: float
    layout: str
    animation: str
    accent: str
    subtitle: str = ""
    asset_path: str | None = None
    transition: str = "fade"
    data: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AssetRecord:
    path: str
    kind: str
    source_url: str
    license: str
    author: str = ""
    title: str = ""
    sha256: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AudioPlan:
    narration_path: Path
    music_path: Path | None
    subtitles_path: Path
    duration: float
    provider: str


@dataclass
class ProjectPaths:
    root: Path
    work: Path
    output: Path
    assets: Path
    frames: Path
    audio: Path
    logs: Path

    @classmethod
    def create(cls, root: Path, work_name: str = "work") -> "ProjectPaths":
        paths = cls(root, root / work_name, root / "output", root / work_name / "assets",
                    root / work_name / "frames", root / work_name / "audio", root / work_name / "logs")
        for path in (paths.work, paths.output, paths.assets, paths.frames, paths.audio, paths.logs):
            path.mkdir(parents=True, exist_ok=True)
        return paths
