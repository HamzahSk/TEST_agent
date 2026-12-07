"""Script generation providers. Manual mode is the supported zero-API path."""

from __future__ import annotations

import json
import os
import re
from abc import ABC, abstractmethod
from typing import Any

import requests

from ai_shorts_studio.core.models import Script, ScriptSegment


class ScriptProvider(ABC):
    @abstractmethod
    def generate(self, topic: str, duration: float, script_text: str | None = None) -> Script:
        raise NotImplementedError


def _segments_from_text(text: str) -> list[ScriptSegment]:
    # Newlines and sentence punctuation make useful edit points for a short.
    parts = [p.strip(" \t\r\n-•") for p in re.split(r"\n+|(?<=[.!?])\s+|\s*\|\s*", text) if p.strip()]
    if not parts:
        return []
    return [ScriptSegment(text=p, visual_hint=("statistic" if re.search(r"\d", p) else "abstract")) for p in parts]


class ManualScriptProvider(ScriptProvider):
    """Uses supplied prose, or a complete deterministic Indonesian script."""

    def generate(self, topic: str, duration: float, script_text: str | None = None) -> Script:
        if script_text:
            stripped = script_text.strip()
            try:
                payload: Any = json.loads(stripped)
                if isinstance(payload, dict) and isinstance(payload.get("segments"), list):
                    segments = [ScriptSegment(**item) for item in payload["segments"]]
                    title = str(payload.get("title") or topic)
                else:
                    segments, title = _segments_from_text(stripped), topic
            except json.JSONDecodeError:
                segments, title = _segments_from_text(stripped), topic
        else:
            title = topic
            segments = [
                ScriptSegment(f"{topic}: satu ide yang layak kamu pahami hari ini.", emphasis="headline", visual_hint="title"),
                ScriptSegment("Kita sering melewatkan detail kecil, padahal detail itulah yang mengubah hasil besar.", visual_hint="abstract"),
                ScriptSegment("Coba mulai dengan satu langkah sederhana, lalu ukur perubahan yang terjadi.", visual_hint="statistic"),
                ScriptSegment("Ketika dilakukan konsisten, kebiasaan kecil membangun momentum yang sulit dihentikan.", visual_hint="quote"),
                ScriptSegment("Simpan video ini dan bagikan ke teman yang membutuhkannya.", emphasis="cta", visual_hint="cta"),
            ]
        if not segments:
            raise ValueError("Script manual tidak berisi segmen yang dapat dibaca")
        return Script(topic=topic, title=title, segments=segments, source="manual")


class OpenAICompatibleProvider(ScriptProvider):
    """Optional provider for any OpenAI-compatible endpoint; never required by the project."""

    def __init__(self, endpoint: str | None = None, api_key: str | None = None, model: str | None = None):
        self.endpoint = endpoint or os.getenv("SCRIPT_API_ENDPOINT", "")
        self.api_key = api_key or os.getenv("SCRIPT_API_KEY", "")
        self.model = model or os.getenv("SCRIPT_API_MODEL", "")

    def generate(self, topic: str, duration: float, script_text: str | None = None) -> Script:
        if not self.endpoint or not self.api_key:
            raise RuntimeError("SCRIPT_API_ENDPOINT dan SCRIPT_API_KEY harus tersedia untuk provider remote")
        prompt = script_text or f"Tulis naskah bahasa Indonesia untuk video vertikal {duration:.0f} detik tentang {topic}."
        try:
            response = requests.post(self.endpoint, headers={"Authorization": f"Bearer {self.api_key}"}, json={
                "model": self.model, "messages": [{"role": "user", "content": prompt}], "temperature": 0.7,
            }, timeout=60)
            response.raise_for_status()
            data = response.json()
            content = data["choices"][0]["message"]["content"]
            if not isinstance(content, str) or not content.strip():
                raise ValueError("konten kosong")
        except requests.RequestException as exc:
            # Never include response bodies, headers, or URLs that could contain keys.
            status = getattr(getattr(exc, "response", None), "status_code", None)
            raise RuntimeError(f"Provider remote gagal: {type(exc).__name__}, HTTP {status}") from None
        except (ValueError, KeyError, IndexError, TypeError):
            raise RuntimeError("Provider remote mengembalikan JSON/choices/content tidak valid") from None
        script = ManualScriptProvider().generate(topic, duration, content)
        script.source = "remote"
        return script
