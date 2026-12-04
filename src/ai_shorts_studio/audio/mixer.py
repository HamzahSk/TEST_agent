"""Mix optional music and effects with ffmpeg when available."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from ai_shorts_studio.audio.synth import scene_sound_effects
from ai_shorts_studio.core.errors import DependencyError
from ai_shorts_studio.core.models import AudioPlan, Scene


def mix_audio(plan: AudioPlan, scenes: list[Scene], output_dir: Path, ffmpeg_bin: str = "ffmpeg") -> Path:
    """Create a single PCM mix; final AAC encoding is done by the render stage."""
    effects = output_dir / "effects.wav"
    scene_sound_effects([s.duration for s in scenes], effects)
    mixed = output_dir / "mix.wav"
    if not shutil.which(ffmpeg_bin):
        # The narration remains usable even in a Python-only smoke test.
        return plan.narration_path
    command = [ffmpeg_bin, "-y", "-i", str(plan.narration_path), "-i", str(plan.music_path), "-i", str(effects),
               "-filter_complex", "[0:a]volume=1.0[n];[1:a]volume=0.42[m];[2:a]volume=1.0[e];[n][m][e]amix=inputs=3:duration=longest:dropout_transition=0[a]",
               "-map", "[a]", "-ar", "44100", "-ac", "2", str(mixed)]
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if result.returncode:
        raise DependencyError(f"FFmpeg gagal mencampur audio: {result.stderr[-1200:]}")
    return mixed
