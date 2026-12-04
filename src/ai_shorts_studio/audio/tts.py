"""Indonesian narration selection: Piper, espeak, supplied audio, then offline tone bed."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from ai_shorts_studio.audio.synth import ambient_music
from ai_shorts_studio.core.errors import DependencyError
from ai_shorts_studio.core.models import AudioPlan, Scene, Script

from .subtitles import write_srt


class VoiceGenerator:
    def __init__(self, output_dir: Path, piper_model: Path | None = None, voice: str = "id"):
        self.output_dir = output_dir
        self.piper_model = piper_model
        self.voice = voice
        output_dir.mkdir(parents=True, exist_ok=True)

    def _try_piper(self, text: str, destination: Path) -> bool:
        if not self.piper_model or not self.piper_model.exists() or not shutil.which("piper"):
            return False
        try:
            with destination.open("wb") as output:
                result = subprocess.run(["piper", "--model", str(self.piper_model), "--output_file", str(destination)],
                                        input=text.encode(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
            return result.returncode == 0 and destination.exists() and destination.stat().st_size > 44
        except (OSError, subprocess.SubprocessError):
            return False

    def _try_espeak(self, text: str, destination: Path) -> bool:
        executable = shutil.which("espeak-ng") or shutil.which("espeak")
        if not executable:
            return False
        try:
            result = subprocess.run([executable, "-v", self.voice or "id", "-w", str(destination), text],
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
            return result.returncode == 0 and destination.exists() and destination.stat().st_size > 44
        except (OSError, subprocess.SubprocessError):
            return False

    def generate(self, script: Script, scenes: list[Scene], duration: float, supplied_audio: Path | None = None) -> AudioPlan:
        narration = self.output_dir / "narration.wav"
        provider = "fallback-tone"
        if supplied_audio:
            if not supplied_audio.exists():
                raise FileNotFoundError(f"Audio narasi tidak ditemukan: {supplied_audio}")
            shutil.copy2(supplied_audio, narration)
            provider = "user-audio"
        elif self._try_piper(script.text, narration):
            provider = "piper"
        elif self._try_espeak(script.text, narration):
            provider = "espeak"
        else:
            raise DependencyError("Tidak ada TTS lokal yang tersedia. Pasang Piper + model suara id, "
                                  "espeak-ng, atau berikan --narration.")
        subtitles = self.output_dir / "subtitles.srt"
        write_srt(scenes, subtitles)
        # Music is intentionally generated locally so the no-key path remains reproducible.
        music = self.output_dir / "music.wav"
        ambient_music(duration, music)
        return AudioPlan(narration_path=narration, music_path=music, subtitles_path=subtitles,
                         duration=duration, provider=provider)
