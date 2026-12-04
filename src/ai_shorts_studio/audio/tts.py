"""Indonesian narration selection: Piper, espeak, supplied audio, or supplied audio."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from ai_shorts_studio.audio.synth import ambient_music
from ai_shorts_studio.core.errors import DependencyError
from ai_shorts_studio.core.models import AudioPlan, Scene, Script

from .subtitles import write_srt


class VoiceGenerator:
    def __init__(self, output_dir: Path, piper_model: Path | None = None, voice: str = "id", ffmpeg_bin: str = "ffmpeg"):
        self.output_dir = output_dir
        self.piper_model = piper_model
        self.voice = voice
        self.ffmpeg = ffmpeg_bin
        output_dir.mkdir(parents=True, exist_ok=True)

    def _try_piper(self, text: str, destination: Path) -> bool:
        if not self.piper_model or not self.piper_model.exists() or not shutil.which("piper"):
            return False
        try:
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
        provider = ""
        if supplied_audio:
            if not supplied_audio.exists():
                raise FileNotFoundError(f"Audio narasi tidak ditemukan: {supplied_audio}")
            shutil.copy2(supplied_audio, narration)
            provider = "user-audio"
        else:
            import wave
            chunks = []
            providers = set()
            for scene in scenes:
                raw = self.output_dir / f"{scene.id}_raw.wav"
                if self._try_piper(scene.text, raw):
                    providers.add("piper")
                elif self._try_espeak(scene.text, raw):
                    providers.add("espeak")
                else:
                    raise DependencyError("Pasang Piper + model Indonesia, espeak-ng, atau berikan --narration")
                with wave.open(str(raw)) as audio:
                    seconds = audio.getnframes() / audio.getframerate()
                # Fit each spoken segment to its own timeline slot, without clipping words.
                speed = max(1.0, seconds / max(0.1, scene.duration - 0.15))
                filters = []
                while speed > 2:
                    filters.append("atempo=2")
                    speed /= 2
                filters.extend([f"atempo={speed:.6f}", "apad", f"atrim=duration={scene.duration}"])
                chunk = self.output_dir / f"{scene.id}.wav"
                result = subprocess.run([self.ffmpeg, "-y", "-v", "error", "-i", str(raw),
                                         "-af", ",".join(filters), "-ar", "22050", "-ac", "1", str(chunk)],
                                        capture_output=True, text=True, timeout=120)
                if result.returncode:
                    raise DependencyError(f"Sinkronisasi narasi gagal: {result.stderr}")
                with wave.open(str(chunk)) as audio:
                    chunks.append(audio.readframes(audio.getnframes()))
            with wave.open(str(narration), "wb") as output:
                output.setparams((1, 2, 22050, 0, "NONE", "not compressed"))
                for chunk in chunks:
                    output.writeframes(chunk)
            provider = "+".join(sorted(providers))
        subtitles = self.output_dir / "subtitles.srt"
        write_srt(scenes, subtitles)
        # Music is intentionally generated locally so the no-key path remains reproducible.
        music = self.output_dir / "music.wav"
        ambient_music(duration, music)
        return AudioPlan(narration_path=narration, music_path=music, subtitles_path=subtitles,
                         duration=duration, provider=provider)
