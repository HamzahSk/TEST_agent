"""Collect only assets with explicit source and licensing metadata."""

from __future__ import annotations

import hashlib
import json
import logging
import mimetypes
from pathlib import Path
from typing import Any

import requests

from ai_shorts_studio.core.models import AssetRecord

LOGGER = logging.getLogger("ai_shorts_studio.assets")


class AssetManager:
    def __init__(self, root: Path, max_bytes: int = 30_000_000):
        self.root = root
        self.max_bytes = max_bytes
        self.root.mkdir(parents=True, exist_ok=True)
        self.manifest_path = self.root / "manifest.json"
        self.records: list[AssetRecord] = []
        if self.manifest_path.exists():
            try:
                self.records = [AssetRecord(**item) for item in json.loads(self.manifest_path.read_text())]
            except (ValueError, TypeError, json.JSONDecodeError):
                LOGGER.warning("Manifest aset rusak; membuat manifest baru")

    def _save(self) -> None:
        self.manifest_path.write_text(json.dumps([r.to_dict() for r in self.records], ensure_ascii=False, indent=2), encoding="utf-8")

    def register(self, path: Path, *, kind: str, source_url: str, license: str, author: str = "", title: str = "") -> AssetRecord:
        if not source_url or not license:
            raise ValueError("Asset harus memiliki source_url dan license")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        existing = next((r for r in self.records if r.sha256 == digest), None)
        if existing:
            return existing
        record = AssetRecord(str(path), kind, source_url, license, author, title, digest)
        self.records.append(record)
        self._save()
        return record

    def download(self, url: str, *, kind: str, source_url: str, license: str, author: str = "", title: str = "") -> AssetRecord | None:
        if not source_url or not license:
            LOGGER.warning("Melewati asset tanpa sumber/lisensi: %s", url)
            return None
        cached = next((r for r in self.records if r.source_url == source_url and r.kind == kind
                       and Path(r.path).exists()
                       and hashlib.sha256(Path(r.path).read_bytes()).hexdigest() == r.sha256), None)
        if cached:
            return cached
        response = requests.get(url, stream=True, timeout=45, headers={"User-Agent": "AI-Shorts-Studio/0.1"})
        response.raise_for_status()
        content_type = response.headers.get("content-type", "").split(";")[0]
        if not content_type.startswith(("image/", "video/")):
            LOGGER.warning("Melewati response non-media %s", content_type)
            return None
        length = int(response.headers.get("content-length", "0") or 0)
        if length > self.max_bytes:
            raise ValueError(f"Asset terlalu besar: {length} bytes")
        ext = mimetypes.guess_extension(content_type) or ".bin"
        tmp = self.root / ".download.tmp"
        total = 0
        with tmp.open("wb") as handle:
            for chunk in response.iter_content(1024 * 128):
                total += len(chunk)
                if total > self.max_bytes:
                    tmp.unlink(missing_ok=True)
                    raise ValueError("Asset melewati batas ukuran")
                handle.write(chunk)
        digest = hashlib.sha256(tmp.read_bytes()).hexdigest()
        existing = next((r for r in self.records if r.sha256 == digest), None)
        if existing:
            tmp.unlink(missing_ok=True)
            return existing
        destination = self.root / f"{digest[:16]}{ext}"
        tmp.replace(destination)
        return self.register(destination, kind=kind, source_url=source_url, license=license, author=author, title=title)

    def collect_wikimedia(self, query: str, limit: int = 3) -> list[AssetRecord]:
        """Use Wikimedia's public API; items without license metadata are rejected."""
        params = {"action": "query", "generator": "search", "gsrsearch": query, "gsrnamespace": 6,
                  "gsrlimit": min(limit * 3, 20), "prop": "imageinfo", "iiprop": "url|extmetadata|mime",
                  "iiurlwidth": 1080, "format": "json", "formatversion": 2}
        response = requests.get("https://commons.wikimedia.org/w/api.php", params=params, timeout=30)
        response.raise_for_status()
        pages = response.json().get("query", {}).get("pages", [])
        found: list[AssetRecord] = []
        for page in pages:
            info = (page.get("imageinfo") or [{}])[0]
            meta: dict[str, Any] = info.get("extmetadata") or {}
            license_name = (meta.get("LicenseShortName") or {}).get("value", "").strip()
            source_url = info.get("descriptionurl") or ""
            image_url = info.get("thumburl") or info.get("url") or ""
            if not license_name or not source_url or not image_url or not info.get("mime", "").startswith("image/"):
                continue
            try:
                record = self.download(image_url, kind="image", source_url=source_url, license=license_name,
                                       author=(meta.get("Artist") or {}).get("value", ""),
                                       title=(meta.get("ImageDescription") or {}).get("value", ""))
            except (requests.RequestException, ValueError) as exc:
                LOGGER.warning("Download Wikimedia gagal: %s", exc)
                continue
            if record:
                found.append(record)
            if len(found) >= limit:
                break
        self._save()
        return found

    def collect_wikimedia_videos(self, query: str, limit: int = 2) -> list[AssetRecord]:
        """Collect Commons video files only when license and source metadata are present."""
        params = {"action": "query", "generator": "search", "gsrsearch": f"filetype:video {query}",
                  "gsrnamespace": 6, "gsrlimit": min(limit * 5, 20), "prop": "imageinfo",
                  "iiprop": "url|extmetadata|mime", "format": "json", "formatversion": 2}
        response = requests.get("https://commons.wikimedia.org/w/api.php", params=params, timeout=30)
        response.raise_for_status()
        pages = response.json().get("query", {}).get("pages", [])
        found: list[AssetRecord] = []
        for page in pages:
            info = (page.get("imageinfo") or [{}])[0]
            meta: dict[str, Any] = info.get("extmetadata") or {}
            license_name = (meta.get("LicenseShortName") or {}).get("value", "").strip()
            source_url = info.get("descriptionurl") or ""
            video_url = info.get("url") or ""
            if not license_name or not source_url or not video_url or not info.get("mime", "").startswith("video/"):
                continue
            try:
                record = self.download(video_url, kind="video", source_url=source_url, license=license_name,
                                       author=(meta.get("Artist") or {}).get("value", ""),
                                       title=(meta.get("ImageDescription") or {}).get("value", ""))
            except (requests.RequestException, ValueError) as exc:
                LOGGER.warning("Download video Wikimedia gagal: %s", exc)
                continue
            if record:
                found.append(record)
            if len(found) >= limit:
                break
        self._save()
        return found

    def collect_pexels(self, query: str, api_key: str, limit: int = 3) -> list[AssetRecord]:
        """Optional Pexels image collector. It is never called without an API key."""
        if not api_key:
            return []
        response = requests.get("https://api.pexels.com/v1/search", params={"query": query, "per_page": limit},
                                headers={"Authorization": api_key}, timeout=30)
        response.raise_for_status()
        found: list[AssetRecord] = []
        for photo in response.json().get("photos", []):
            url = photo.get("src", {}).get("large2x") or photo.get("src", {}).get("large")
            source_url = photo.get("url", "")
            if not url or not source_url:
                continue
            try:
                record = self.download(url, kind="image", source_url=source_url, license="Pexels License",
                                       author=str(photo.get("photographer", "")), title=str(photo.get("alt", "")))
            except (requests.RequestException, ValueError) as exc:
                LOGGER.warning("Download Pexels gagal: %s", exc)
                continue
            if record:
                found.append(record)
        return found

    def collect_pexels_videos(self, query: str, api_key: str, limit: int = 2) -> list[AssetRecord]:
        if not api_key:
            return []
        response = requests.get("https://api.pexels.com/videos/search", params={"query": query, "per_page": limit},
                                headers={"Authorization": api_key}, timeout=30)
        response.raise_for_status()
        found: list[AssetRecord] = []
        for video in response.json().get("videos", []):
            files = sorted(video.get("video_files", []), key=lambda f: (f.get("width", 9999), f.get("file_size", 999999999)))
            source_file = next((f for f in files if f.get("link") and f.get("file_type", "").startswith("video/")), None)
            if not source_file or not video.get("url"):
                continue
            try:
                record = self.download(source_file["link"], kind="video", source_url=video["url"],
                                       license="Pexels License", author=str(video.get("user", {}).get("name", "")),
                                       title=str(video.get("url", "")))
            except (requests.RequestException, ValueError) as exc:
                LOGGER.warning("Download video Pexels gagal: %s", exc)
                continue
            if record:
                found.append(record)
        return found

    def collect(self, query: str, *, enabled: bool = False, pexels_api_key: str | None = None) -> list[AssetRecord]:
        if not enabled:
            LOGGER.info("Asset remote dilewati (offline mode); memakai abstract backgrounds")
            return self.records
        records = []
        for collector in (self.collect_wikimedia, self.collect_wikimedia_videos):
            try:
                records.extend(collector(query))
            except requests.RequestException as exc:
                LOGGER.warning("Collector remote tidak tersedia; memakai visual lokal: %s", exc)
        if pexels_api_key:
            records += self.collect_pexels(query, pexels_api_key) + self.collect_pexels_videos(query, pexels_api_key)
        return records
