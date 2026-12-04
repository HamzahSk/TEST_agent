"""Dependency-free WAV generation for original background music and transition effects."""

from __future__ import annotations

import math
import struct
import wave
from pathlib import Path


SAMPLE_RATE = 22050


def _write_mono(path: Path, samples: list[float]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(SAMPLE_RATE)
        out.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, value)) * 32767)) for value in samples))


def ambient_music(duration: float, path: Path) -> None:
    samples: list[float] = []
    chord = [110.0, 138.59, 164.81, 220.0]
    for n in range(int(duration * SAMPLE_RATE)):
        t = n / SAMPLE_RATE
        swell = 0.022 + 0.014 * (0.5 + 0.5 * math.sin(2 * math.pi * t / 8.0))
        value = sum(math.sin(2 * math.pi * f * t) for f in chord) / len(chord)
        samples.append(swell * value)
    _write_mono(path, samples)


def scene_sound_effects(scene_durations: list[float], path: Path) -> None:
    total = sum(scene_durations)
    samples = [0.0] * int(total * SAMPLE_RATE)
    cursor = 0
    for index, duration in enumerate(scene_durations):
        pos = cursor + int(0.08 * SAMPLE_RATE)
        for n in range(min(int(0.22 * SAMPLE_RATE), len(samples) - pos)):
            samples[pos + n] += 0.035 * math.sin(2 * math.pi * (520 + index * 55) * n / SAMPLE_RATE) * max(0, 1 - n / (0.22 * SAMPLE_RATE))
        cursor += int(duration * SAMPLE_RATE)
    _write_mono(path, samples)
