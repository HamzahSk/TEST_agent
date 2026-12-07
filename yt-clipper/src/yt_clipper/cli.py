"""CLI ``yt-clipper``."""

from __future__ import annotations

import argparse
import logging
import sys

from .cookies import CookieError, cookie_names, resolve_cookie_file
from .downloader import DEFAULT_MAX_HEIGHT, DownloadError, download_video

LOGGER = logging.getLogger("yt_clipper")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="yt-clipper",
        description="Unduh video YouTube dengan login cookie opsional.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    download = subparsers.add_parser("download", help="Unduh satu video YouTube")
    download.add_argument("--url", required=True, help="URL video YouTube")
    download.add_argument(
        "--output-dir",
        default="yt-clipper/output",
        help="Direktori hasil unduhan (default: yt-clipper/output)",
    )
    download.add_argument(
        "--cookies",
        default=None,
        help=(
            "File cookie login: header mentah, snippet setRequestHeader, atau "
            "format Netscape. Bisa juga lewat env YTDLP_COOKIES / YTDLP_COOKIES_FILE."
        ),
    )
    download.add_argument(
        "--max-height",
        type=int,
        default=DEFAULT_MAX_HEIGHT,
        help=f"Batas resolusi vertikal (default: {DEFAULT_MAX_HEIGHT})",
    )
    download.add_argument("--verbose", action="store_true", help="Log debug")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s %(message)s",
    )

    try:
        cookie_file = resolve_cookie_file(args.cookies)
        if cookie_file is not None:
            names = cookie_names(cookie_file.read_text(encoding="utf-8"))
            LOGGER.info(
                "Cookie login dipakai (%d cookie: %s).", len(names), ", ".join(names)
            )
        else:
            LOGGER.warning(
                "Tidak ada cookie login. Video yang butuh akun akan gagal dengan "
                "bot-check; set secret YTDLP_COOKIES atau pakai --cookies."
            )

        result = download_video(
            args.url,
            args.output_dir,
            cookies_file=cookie_file,
            max_height=args.max_height,
        )
    except (CookieError, DownloadError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    print(f"video: {result.path}")
    if result.title:
        print(f"judul: {result.title}")
    if result.duration:
        print(f"durasi: {result.duration:.1f} detik")
    if result.width and result.height:
        print(f"resolusi: {result.width}x{result.height}")
    print(f"cookie: {'ya' if result.cookies_used else 'tidak'}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
