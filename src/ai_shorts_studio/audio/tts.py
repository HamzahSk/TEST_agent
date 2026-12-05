"""Indonesian narration selection: Piper, espeak, supplied audio, or supplied audio."""

from __future__ import annotations

import json
import logging
import shutil
import subprocess
from pathlib import Path

from ai_shorts_studio.audio.synth import ambient_music
from ai_shorts_studio.core.errors import DependencyError
from ai_shorts_studio.core.models import AudioPlan, Scene, Script

from .subtitles import write_srt, segment_cues, refine_whisper


class VoiceGenerator:
    def __init__(self, output_dir: Path, piper_model: Path | None = None, voice: str = "id", ffmpeg_bin: str = "ffmpeg"):
        self.output_dir = output_dir
        self.piper_model = piper_model
        self.voice = voice
        self.ffmpeg = ffmpeg_bin
        output_dir.mkdir(parents=True, exist_ok=True)

    def _try_piper(self, text: str, destination: Path) -> bool:
        if not self.piper_model:
            return False
        config = Path(str(self.piper_model) + ".json")
        if not self.piper_model.is_file() or not config.is_file():
            raise DependencyError("Piper membutuhkan model .onnx dan pasangan .onnx.json")
        try:
            json.loads(config.read_text())
        except (ValueError, OSError) as exc:
            raise DependencyError(f"Konfigurasi Piper tidak valid: {exc}") from exc
        if not shutil.which("piper"):
            raise DependencyError("Model Piper dipilih tetapi executable piper tidak tersedia")
        try:
            result = subprocess.run(["piper", "--model", str(self.piper_model), "--config", str(config), "--output_file", str(destination)],
                                    input=text.encode(), capture_output=True, timeout=120)
        except (OSError, subprocess.SubprocessError) as exc:
            raise DependencyError(f"Piper gagal: {exc}") from exc
        if result.returncode or not destination.exists() or destination.stat().st_size <= 44:
            raise DependencyError(f"Piper gagal: {result.stderr.decode(errors='replace')[-600:]}")
        return True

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

    def generate(self, script: Script, scenes: list[Scene], duration: float, supplied_audio: Path | None = None, whisper_model: str | None = None) -> AudioPlan:
        narration = self.output_dir / "narration.wav"
        provider = ""
        if supplied_audio:
            if not supplied_audio.exists():
                raise FileNotFoundError(f"Audio narasi tidak ditemukan: {supplied_audio}")
            # Decode any supported container into a real PCM WAV and measure samples.
            raw = self.output_dir / "supplied.wav"
            result = subprocess.run([self.ffmpeg, "-y", "-v", "error", "-i", str(supplied_audio), "-vn", "-ar", "22050", "-ac", "1", str(raw)], capture_output=True, text=True)
            if result.returncode:
                raise DependencyError(f"Decode narasi gagal: {result.stderr[-600:]}")
            import wave
            with wave.open(str(raw)) as stream:
                seconds = stream.getnframes() / stream.getframerate()
            logging.getLogger(__name__).warning("Narasi eksternal %.3fs; target %.3fs; selisih %+.3fs. Audio dipercepat bila terlalu panjang, dipad bila pendek.", seconds, duration, seconds - duration)
            speed = max(1, seconds / duration)
            filters = []
            remaining = speed
            while remaining > 2:
                filters.append("atempo=2")
                remaining /= 2
            filters += [f"atempo={remaining}", "apad", f"atrim=duration={duration}"]
            result = subprocess.run([self.ffmpeg, "-y", "-v", "error", "-i", str(raw), "-af", ",".join(filters), str(narration)], capture_output=True, text=True)
            if result.returncode:
                raise DependencyError(f"Penyesuaian narasi gagal: {result.stderr[-600:]}")
            offset = 0.0
            for scene in scenes:
                segment_cues(scene, max(0, min(scene.duration, seconds / speed - offset)))
                offset += scene.duration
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
                segment_cues(scene, min(scene.duration, seconds / max(1, seconds / max(0.1, scene.duration - 0.15))))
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
        if whisper_model:
            refine_whisper(narration, scenes, whisper_model)
        write_srt(scenes, subtitles)
        # Music is intentionally generated locally so the no-key path remains reproducible.
        music = self.output_dir / "music.wav"
        ambient_music(duration, music)
        return AudioPlan(narration_path=narration, music_path=music, subtitles_path=subtitles,
                         duration=duration, provider=provider)
