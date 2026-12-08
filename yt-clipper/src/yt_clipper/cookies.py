"""Konversi cookie login YouTube ke format yang dipahami yt-dlp.

yt-dlp membaca file cookie Netscape. Orang biasanya menyalin cookie dari
DevTools sebagai salah satu dari:

- ``xhr.setRequestHeader('Cookie', 'SID=...; HSID=...');``
- ``Cookie: SID=...; HSID=...``
- ``document.cookie = 'SID=...; HSID=...'``
- string mentah ``SID=...; HSID=...``
- file Netscape yang sudah jadi

Modul ini menormalkan semuanya menjadi file Netscape dengan permission 0600.
Nilai cookie tidak pernah ditulis ke log; hanya nama cookie yang dilaporkan.
"""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path
from typing import Iterable

DEFAULT_DOMAIN = ".youtube.com"
# 2038-01-19. Expiry jauh di depan supaya yt-dlp tidak membuang cookie sebagai
# session cookie saat menulis ulang jar-nya.
DEFAULT_EXPIRY = 2_147_483_647

NETSCAPE_HEADER = (
    "# Netscape HTTP Cookie File\n"
    "# Dibuat oleh yt-clipper dari cookie login. Jangan pernah di-commit.\n"
)

_JS_HEADER_RE = re.compile(
    r"""setRequestHeader\s*\(\s*['"]Cookie['"]\s*,\s*(?P<quote>['"])(?P<value>.*?)(?P=quote)""",
    re.DOTALL,
)
_JS_DOCUMENT_RE = re.compile(
    r"""document\.cookie\s*=\s*(?P<quote>['"])(?P<value>.*?)(?P=quote)""",
    re.DOTALL,
)
_HEADER_LINE_RE = re.compile(r"^\s*Cookie\s*:\s*(?P<value>.+)$", re.IGNORECASE)
_SAFE_NAME_RE = re.compile(r"^[!#$%&'*+.^_`|~0-9A-Za-z-]+$")


class CookieError(RuntimeError):
    """Isi cookie tidak bisa diparse atau disimpan."""


def extract_cookie_header(raw: str) -> str:
    """Ambil string ``name=value; name=value`` dari input apa pun."""
    text = raw.strip()
    if not text:
        raise CookieError("Isi cookie kosong.")

    for pattern in (_JS_HEADER_RE, _JS_DOCUMENT_RE):
        match = pattern.search(text)
        if match:
            return match.group("value").strip()

    first_line = text.splitlines()[0]
    header_match = _HEADER_LINE_RE.match(first_line)
    if header_match:
        return header_match.group("value").strip()

    return text


def parse_cookie_pairs(header: str) -> list[tuple[str, str]]:
    """Pecah header cookie menjadi pasangan (nama, nilai)."""
    pairs: list[tuple[str, str]] = []
    for chunk in header.split(";"):
        name, separator, value = chunk.partition("=")
        name = name.strip().strip("\"'")
        value = value.strip().strip("\"'")
        if not separator or not name:
            continue
        pairs.append((name, value))

    if not pairs:
        raise CookieError("Tidak ada pasangan name=value yang bisa dibaca dari cookie.")
    return pairs


def is_netscape_cookie_file(text: str) -> bool:
    """True bila teks sudah berupa file cookie Netscape."""
    lines = text.splitlines()
    if not lines:
        return False
    if "Netscape HTTP Cookie File" in lines[0]:
        return True

    for line in lines:
        if not line.strip() or line.startswith("#"):
            continue
        return len(line.split("\t")) == 7
    return False


def to_netscape(
    pairs: Iterable[tuple[str, str]],
    *,
    domain: str = DEFAULT_DOMAIN,
    expires_at: int = DEFAULT_EXPIRY,
) -> str:
    """Bangun isi file cookie Netscape dari pasangan cookie."""
    lines = [NETSCAPE_HEADER.rstrip("\n")]
    for name, value in pairs:
        if not _SAFE_NAME_RE.match(name):
            raise CookieError(f"Nama cookie tidak valid: {name!r}")
        if "\t" in value or "\n" in value or "\r" in value:
            raise CookieError(f"Nilai cookie {name!r} berisi karakter yang tidak diizinkan.")
        lines.append("\t".join((domain, "TRUE", "/", "TRUE", str(expires_at), name, value)))
    return "\n".join(lines) + "\n"


def normalize_cookie_text(raw: str, *, domain: str = DEFAULT_DOMAIN) -> str:
    """Kembalikan isi file cookie Netscape dari input mentah apa pun."""
    if not raw.strip():
        raise CookieError("Isi cookie kosong.")
    if is_netscape_cookie_file(raw):
        return raw.rstrip("\n") + "\n"
    return to_netscape(parse_cookie_pairs(extract_cookie_header(raw)), domain=domain)


def cookie_names(cookie_text: str) -> list[str]:
    """Daftar nama cookie (tanpa nilai) untuk logging aman."""
    names: list[str] = []
    for line in cookie_text.splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        fields = line.split("\t")
        if len(fields) == 7:
            names.append(fields[5])
    return sorted(names)


def write_cookie_file(cookie_text: str, destination: str | Path) -> Path:
    """Tulis file cookie dengan permission 0600."""
    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(cookie_text)
    try:
        os.chmod(path, 0o600)
    except OSError:
        # Windows tidak sepenuhnya mendukung mode POSIX; abaikan.
        pass
    return path


def resolve_cookie_file(
    explicit_file: str | Path | None = None,
    *,
    inline_env: str = "YTDLP_COOKIES",
    file_env: str = "YTDLP_COOKIES_FILE",
    use_env: bool = True,
    domain: str = DEFAULT_DOMAIN,
    directory: str | Path | None = None,
) -> Path | None:
    """Siapkan file cookie siap pakai, atau ``None`` bila tidak ada cookie.

    Urutan prioritas: ``explicit_file``, env ``YTDLP_COOKIES`` (isi cookie
    mentah, dipakai workflow dari GitHub secret), lalu ``YTDLP_COOKIES_FILE``.
    """
    raw: str | None = None

    if explicit_file:
        path = Path(explicit_file)
        if not path.is_file():
            raise CookieError(f"File cookie tidak ditemukan: {path}")
        raw = path.read_text(encoding="utf-8")
    elif use_env and os.environ.get(inline_env, "").strip():
        raw = os.environ[inline_env]
    elif use_env and os.environ.get(file_env, "").strip():
        path = Path(os.environ[file_env].strip())
        if not path.is_file():
            raise CookieError(f"File cookie dari {file_env} tidak ditemukan: {path}")
        raw = path.read_text(encoding="utf-8")

    if raw is None:
        return None

    normalized = normalize_cookie_text(raw, domain=domain)
    base = Path(directory) if directory else Path(tempfile.mkdtemp(prefix="ytclipper-cookies-"))
    return write_cookie_file(normalized, base / "yt-cookies.txt")
