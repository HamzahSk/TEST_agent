#!/usr/bin/env python3
"""Unggah cookie login YouTube ke GitHub Actions secret.

Cookie yang disalin dari DevTools (``xhr.setRequestHeader('Cookie', '...')``),
header ``Cookie:``, ``document.cookie``, atau file Netscape akan dinormalkan
lalu disimpan sebagai secret repository lewat GitHub CLI (``gh``). Script ini
tidak pernah mencetak nilai cookie, hanya jumlah dan nama cookie.

Contoh:
    # ditempel langsung di terminal (tanpa pipe, tanpa --from-file)
    python yt-clipper/scripts/upload_cookies.py --repo OWNER/REPO

    # dari file
    python yt-clipper/scripts/upload_cookies.py \\
        --repo OWNER/REPO --from-file ~/Downloads/cookie.txt

    # dari pipe di macOS/Linux
    pbpaste | python yt-clipper/scripts/upload_cookies.py --repo OWNER/REPO

    # cek hasil konversi tanpa menyentuh secret
    pbpaste | python yt-clipper/scripts/upload_cookies.py --dry-run
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from yt_clipper.cookies import (  # noqa: E402
    DEFAULT_DOMAIN,
    CookieError,
    cookie_names,
    normalize_cookie_text,
    write_cookie_file,
)

DEFAULT_SECRET = "YTDLP_COOKIES"


def read_interactive() -> str:
    print("Tempel cookie YouTube di bawah ini (snippet DevTools, header `Cookie: ...`,")
    print("atau isi file Netscape). Bisa lebih dari satu baris.")
    print("Tekan Enter pada baris kosong untuk selesai, Ctrl-C untuk membatalkan.\n")

    lines: list[str] = []
    while True:
        prompt = "cookie> " if not lines else "      > "
        try:
            line = input(prompt)
        except EOFError:
            print()
            break
        except KeyboardInterrupt:
            print()
            raise CookieError("Dibatalkan oleh pengguna.") from None
        if not line.strip():
            break
        lines.append(line)

    if not lines:
        raise CookieError(
            "Tidak ada cookie yang ditempel. Jalankan lagi, atau pakai --from-file cookie.txt."
        )
    return "\n".join(lines)


def read_raw_cookie(from_file: str | None) -> str:
    if from_file and from_file != "-":
        try:
            return Path(from_file).read_text(encoding="utf-8")
        except OSError as exc:
            raise CookieError(f"Tidak bisa membaca {from_file}: {exc}") from exc

    # `--from-file -` atau dijalankan di terminal tanpa pipe: minta tempel langsung.
    if from_file == "-" or sys.stdin.isatty():
        return read_interactive()

    data = sys.stdin.read()
    if not data.strip():
        raise CookieError(
            "Tidak ada input cookie. Tempel di terminal, pipe teks cookie ke script ini, "
            "atau pakai --from-file."
        )
    return data


def detect_repository(gh: str) -> str | None:
    try:
        completed = subprocess.run(
            [gh, "repo", "view", "--json", "nameWithOwner", "-q", ".nameWithOwner"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return None
    name = completed.stdout.strip()
    return name or None


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Simpan cookie login YouTube ke GitHub Actions secret.",
    )
    parser.add_argument(
        "--repo",
        default=None,
        help="owner/nama-repo. Default: repo yang terdeteksi oleh gh di direktori ini.",
    )
    parser.add_argument(
        "--name",
        default=DEFAULT_SECRET,
        help=f"Nama secret (default: {DEFAULT_SECRET}).",
    )
    parser.add_argument(
        "--from-file",
        default=None,
        metavar="PATH",
        help="Baca cookie dari file ini. Pakai `-` untuk menempel di terminal.",
    )
    parser.add_argument(
        "--domain",
        default=DEFAULT_DOMAIN,
        help=f"Domain cookie untuk file Netscape (default: {DEFAULT_DOMAIN}).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Hanya tampilkan hasil konversi, jangan ubah secret.",
    )
    parser.epilog = (
        "Tanpa pipe dan tanpa --from-file, script meminta cookie ditempel langsung "
        "di terminal (selesai dengan baris kosong)."
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    try:
        cookie_text = normalize_cookie_text(
            read_raw_cookie(args.from_file), domain=args.domain
        )
    except CookieError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    names = cookie_names(cookie_text)
    print(f"{len(names)} cookie siap dipakai: {', '.join(names)}")

    if args.dry_run:
        print("Dry run: secret tidak diubah.")
        return 0

    gh = shutil.which("gh")
    if gh is None:
        print(
            "ERROR: GitHub CLI (gh) tidak ditemukan. Pasang dari https://cli.github.com "
            "lalu jalankan `gh auth login`.",
            file=sys.stderr,
        )
        return 3

    repository = args.repo or detect_repository(gh)
    if not repository:
        print(
            "ERROR: repo tidak diketahui. Jalankan di dalam clone repo atau isi --repo owner/nama.",
            file=sys.stderr,
        )
        return 3

    temp_dir = Path(tempfile.mkdtemp(prefix="ytclipper-secret-"))
    cookie_path = write_cookie_file(cookie_text, temp_dir / "yt-cookies.txt")
    try:
        with cookie_path.open("rb") as handle:
            completed = subprocess.run(
                [gh, "secret", "set", args.name, "--repo", repository],
                stdin=handle,
                capture_output=True,
                text=True,
                check=False,
            )
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)

    if completed.returncode != 0:
        detail = " ".join((completed.stderr or completed.stdout or "").split())
        print(f"ERROR: `gh secret set` gagal (kode {completed.returncode}): {detail}", file=sys.stderr)
        return 4

    print(f"Secret {args.name} diperbarui di {repository}.")
    print("Jalankan workflow 'yt-clipper' dari tab Actions untuk memakai cookie ini.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
