"""Unduh video YouTube lewat yt-dlp, dengan cookie login opsional.

Kegagalan yang paling sering terjadi di CI adalah bot-check YouTube
("Sign in to confirm you're not a bot" / HTTP 403). Modul ini meneruskan file
cookie login ke yt-dlp dan mengubah pesan error tersebut menjadi instruksi yang
bisa ditindaklanjuti tanpa membocorkan isi cookie.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

DEFAULT_MAX_HEIGHT = 1080

AUTH_ERROR_MARKERS = (
    "sign in to confirm",
    "not a bot",
    "confirm you're not a bot",
    "confirm your age",
    "private video",
    "members-only",
    "login required",
    "http error 403",
    "use --cookies",
    "video unavailable",
)


class DownloadError(RuntimeError):
    """yt-dlp tidak bisa mengunduh video yang diminta."""


@dataclass(frozen=True)
class DownloadResult:
    url: str
    path: Path
    video_id: str | None
    title: str | None
    duration: float | None
    width: int | None
    height: int | None
    cookies_used: bool


def format_selector(max_height: int = DEFAULT_MAX_HEIGHT) -> str:
    """Selector yt-dlp yang dibatasi ke ``max_height`` dan diakhiri fallback."""
    height = max(144, min(int(max_height), 2160))
    return (
        f"bv*[height<={height}][ext=mp4]+ba[ext=m4a]/"
        f"b[height<={height}][ext=mp4]/"
        f"bv*[height<={height}]+ba/"
        f"b[height<={height}]"
    )


def is_auth_error(message: str) -> bool:
    """True bila pesan yt-dlp menandakan butuh login/usia/region."""
    lowered = (message or "").lower()
    return any(marker in lowered for marker in AUTH_ERROR_MARKERS)


def _sanitize(message: str, limit: int = 700) -> str:
    text = " ".join(str(message).split())
    if len(text) <= limit:
        return text
    return text[: limit - 3] + "..."


def explain_failure(message: str, *, cookies_used: bool) -> str:
    """Ubah error yt-dlp menjadi pesan yang bisa ditindaklanjuti."""
    detail = _sanitize(message)
    if not is_auth_error(message):
        return f"Unduhan gagal: {detail}"
    if cookies_used:
        return (
            "YouTube menolak permintaan padahal cookie login dipakai. Cookie "
            "kemungkinan kedaluwarsa atau tidak berhak atas video ini. Perbarui "
            f"secret YTDLP_COOKIES, lalu jalankan ulang. Detail: {detail}"
        )
    return (
        "YouTube meminta login (bot-check, batas usia, atau region). Isi secret "
        f"YTDLP_COOKIES dengan cookie login, atau pakai --cookies. Detail: {detail}"
    )


def download_video(
    url: str,
    output_dir: str | Path,
    *,
    cookies_file: str | Path | None = None,
    max_height: int = DEFAULT_MAX_HEIGHT,
    retries: int = 5,
    socket_timeout: int = 30,
    overwrite: bool = False,
    extra_opts: dict[str, Any] | None = None,
    cookies_from_browser: str | None = None,
) -> DownloadResult:
    """Unduh satu video dan kembalikan metadata hasilnya.

    ``cookies_file`` harus berupa file Netscape (lihat
    :func:`yt_clipper.cookies.resolve_cookie_file`).
    """
    if not url or not url.strip():
        raise DownloadError("URL YouTube kosong.")

    parsed = urlparse(url.strip())
    hostname = (parsed.hostname or "").lower()
    if hostname.startswith("www."):
        hostname = hostname[4:]
    if parsed.scheme not in {"http", "https"} or hostname not in {
        "youtube.com",
        "m.youtube.com",
        "music.youtube.com",
        "youtu.be",
    }:
        raise DownloadError("URL harus berasal dari YouTube.")

    if cookies_file is not None and cookies_from_browser is not None:
        raise DownloadError("Pilih --cookies atau --cookies-from-browser, jangan keduanya.")

    cookie_path = Path(cookies_file) if cookies_file else None
    if cookie_path is not None and not cookie_path.is_file():
        raise DownloadError(f"File cookie tidak ditemukan: {cookie_path}")

    try:
        import yt_dlp
    except ImportError as exc:  # pragma: no cover - bergantung environment
        raise DownloadError(
            "yt-dlp belum terpasang. Jalankan: python -m pip install 'yt-dlp>=2024.4.9'"
        ) from exc

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    options: dict[str, Any] = {
        "format": format_selector(max_height),
        "outtmpl": str(out_dir / "source.%(ext)s"),
        "noplaylist": True,
        "merge_output_format": "mp4",
        "restrictfilenames": True,
        "overwrites": overwrite,
        "retries": retries,
        "fragment_retries": retries,
        "socket_timeout": socket_timeout,
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "consoletitle": False,
    }
    if cookie_path is not None:
        options["cookiefile"] = str(cookie_path)
    if cookies_from_browser:
        options["cookiesfrombrowser"] = _parse_browser_spec(cookies_from_browser)
    if extra_opts:
        options.update(extra_opts)

    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(url, download=True) or {}
            prepared = Path(ydl.prepare_filename(info))
    except Exception as exc:
        raise DownloadError(
            explain_failure(
                str(exc), cookies_used=cookie_path is not None or bool(cookies_from_browser)
            )
        ) from exc

    path: Path | None = None
    for candidate in (prepared, prepared.with_suffix(".mp4")):
        if candidate.is_file():
            path = candidate
            break
    if path is None:
        matches = sorted(out_dir.glob("source.*"))
        path = matches[0] if matches else None
    if path is None:
        raise DownloadError(
            f"Unduhan selesai tetapi file hasil tidak ditemukan di {out_dir}."
        )

    return DownloadResult(
        url=url,
        path=path,
        video_id=info.get("id"),
        title=info.get("title"),
        duration=_as_float(info.get("duration")),
        width=_as_int(info.get("width")),
        height=_as_int(info.get("height")),
        cookies_used=cookie_path is not None or bool(cookies_from_browser),
    )


def download(
    url: str,
    directory: str | Path,
    *,
    cookies_file: str | Path | None = None,
    max_height: int = DEFAULT_MAX_HEIGHT,
    cookies_from_browser: str | None = None,
) -> Path:
    """Kompatibilitas API pipeline lama: unduh dan kembalikan path video."""
    return download_video(
        url,
        directory,
        cookies_file=cookies_file,
        max_height=max_height,
        cookies_from_browser=cookies_from_browser,
    ).path


def _parse_browser_spec(value: str) -> tuple[str, ...]:
    """Parse ``browser[:profile[:keyring]]`` untuk yt-dlp."""
    fields = tuple(part.strip() for part in value.split(":") if part.strip())
    if not fields or len(fields) > 3:
        raise DownloadError(
            "Format --cookies-from-browser harus browser[:profile[:keyring]]."
        )
    return fields


def _as_int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _as_float(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
