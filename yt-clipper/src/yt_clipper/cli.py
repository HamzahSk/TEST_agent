"""Command line interface for downloading and producing YouTube clips."""
from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from .cookies import CookieError, cookie_names, resolve_cookie_file
from .downloader import DEFAULT_MAX_HEIGHT, DownloadError, download, download_video

LOGGER = logging.getLogger("yt_clipper")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="yt-clipper",
        description="Unduh video YouTube lalu buat klip highlight, atau hanya unduh.",
    )
    parser.add_argument("--url", help="URL video YouTube (mode pipeline)")
    parser.add_argument("--input", type=Path, help="Video lokal untuk pipeline tanpa YouTube")
    parser.add_argument("--aspect-ratio", choices=("9:16", "16:9", "1:1", "4:5"), default="9:16")
    parser.add_argument("--crop-mode", choices=("auto", "smart-track", "center", "blur-pad"), default="auto")
    parser.add_argument("--crf", type=int, choices=range(0, 52), default=24)
    parser.add_argument("--clip-duration", type=float, default=45)
    parser.add_argument("--min-duration", type=float)
    parser.add_argument("--max-duration", type=float)
    parser.add_argument("--topic", default="", help="Topik atau frasa yang diprioritaskan")
    parser.add_argument("--max-clips", type=int, default=3)
    parser.add_argument("--subtitle-style", choices=("modern", "karaoke"), default="karaoke")
    parser.add_argument("--subtitle-size", choices=("medium", "large", "xlarge"), default="large")
    parser.add_argument("--whisper-model", default="base")
    parser.add_argument("--language", default="id")
    parser.add_argument("--local-model-only", action="store_true")
    parser.add_argument("--burn-subtitles", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--output-dir", type=Path, default=Path("output/yt-clipper"))
    parser.add_argument("--cookies", help="File cookie Netscape atau header Cookie mentah")
    parser.add_argument("--cookies-from-browser", metavar="BROWSER[:PROFILE[:KEYRING]]")
    parser.add_argument("--no-cookies", action="store_true", help="Abaikan cookie dari environment")

    subparsers = parser.add_subparsers(dest="command")
    download_parser = subparsers.add_parser("download", help="Unduh satu video tanpa transkripsi")
    download_parser.add_argument("--url", required=True, dest="download_url")
    download_parser.add_argument("--output-dir", default="yt-clipper/output", dest="download_output_dir")
    download_parser.add_argument("--cookies", dest="download_cookies")
    download_parser.add_argument("--cookies-from-browser", dest="download_browser")
    download_parser.add_argument("--no-cookies", action="store_true", dest="download_no_cookies")
    download_parser.add_argument("--max-height", type=int, default=DEFAULT_MAX_HEIGHT)
    download_parser.add_argument("--verbose", action="store_true")
    return parser


def _cookie_file(path: str | None, *, no_cookies: bool, browser: str | None):
    if browser and path:
        raise CookieError("Pilih --cookies atau --cookies-from-browser, jangan keduanya.")
    return resolve_cookie_file(path, use_env=not no_cookies and not bool(browser))


def _log_cookie_file(path: Path | None, browser: str | None = None) -> None:
    if browser:
        LOGGER.info("Cookie browser dipakai (%s).", browser.split(":", 1)[0])
        return
    if path is None:
        LOGGER.warning("Tidak ada cookie login. Video yang butuh akun dapat gagal pada bot-check; set YTDLP_COOKIES atau gunakan --cookies.")
        return
    names = cookie_names(path.read_text(encoding="utf-8"))
    LOGGER.info("Cookie login dipakai (%d cookie: %s).", len(names), ", ".join(names))


def _run_download(args: argparse.Namespace) -> int:
    try:
        cookies = _cookie_file(args.download_cookies, no_cookies=args.download_no_cookies, browser=args.download_browser)
        _log_cookie_file(cookies, args.download_browser)
        result = download_video(args.download_url, args.download_output_dir, cookies_file=cookies, cookies_from_browser=args.download_browser, max_height=args.max_height)
    except (CookieError, DownloadError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print(f"video: {result.path}")
    if result.title:
        print(f"judul: {result.title}")
    if result.duration is not None:
        print(f"durasi: {result.duration:.1f} detik")
    if result.width and result.height:
        print(f"resolusi: {result.width}x{result.height}")
    print(f"cookie: {'ya' if result.cookies_used else 'tidak'}")
    return 0


def _run_pipeline(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    if bool(args.url) == bool(args.input):
        parser.error("pilih tepat satu dari --url atau --input")
    if args.clip_duration <= 0 or args.max_clips <= 0:
        parser.error("clip-duration dan max-clips harus positif")
    if args.cookies_from_browser and args.input:
        parser.error("--cookies-from-browser hanya dapat dipakai bersama --url")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, handlers=[logging.FileHandler(args.output_dir / "execution.log"), logging.StreamHandler()], force=True)
    try:
        cookies = _cookie_file(args.cookies, no_cookies=args.no_cookies, browser=args.cookies_from_browser)
        if args.url:
            _log_cookie_file(cookies, args.cookies_from_browser)
        from .analyzer import highlights
        from .editor import output_size, probe, render, pacing_ranges, retime_segments
        from .smart_crop import track
        from .transcriber import subtitles, transcribe
        video = args.input
        if video is None:
            video = download(args.url, args.output_dir, cookies_file=cookies, max_height=DEFAULT_MAX_HEIGHT, cookies_from_browser=args.cookies_from_browser)
        if not video.is_file():
            raise FileNotFoundError(f"Video sumber tidak ditemukan: {video}")
        LOGGER.info("Transcribing %s", video)
        transcript = transcribe(video, args.whisper_model, args.language, args.local_model_only)
        metadata = probe(video)
        stream = next(s for s in metadata["streams"] if s["codec_type"] == "video")
        size = output_size(stream["width"], stream["height"], args.aspect_ratio)
        subtitles(transcript, args.output_dir / "transcript", *size, args.subtitle_style, args.subtitle_size)
        duration = float(probe(video)["format"]["duration"])
        windows = highlights(video, transcript, duration, args.clip_duration, args.max_clips, topic=args.topic, min_duration=args.min_duration, max_duration=args.max_duration)
        if not windows:
            raise RuntimeError("Tidak ada jendela highlight yang bisa dirender.")
        (args.output_dir / "highlights.json").write_text(
            json.dumps(windows, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        clips = []
        for index, window in enumerate(windows, 1):
            start, end = window["start"], window["end"]
            shifted = []
            for segment in transcript:
                if segment["start"] < end and segment["end"] > start:
                    shifted.append(dict(start=max(0, segment["start"] - start), end=min(end, segment["end"]) - start, text=segment["text"], words=[dict(start=max(0, word["start"] - start), end=min(end, word["end"]) - start, word=word["word"]) for word in segment.get("words", []) if word["start"] < end and word["end"] > start]))
            prefix = args.output_dir / f"clip-{index:02}"
            ranges = pacing_ranges(video, start, end, shifted)
            shifted = retime_segments(shifted, start, ranges)
            subtitles(shifted, prefix, *size, args.subtitle_style, args.subtitle_size)
            points = track(video, start, end) if args.crop_mode in ("auto", "smart-track") else []
            prefix.with_suffix(".tracking.json").write_text(json.dumps(points), encoding="utf-8")
            render(video, prefix.with_suffix(".mp4"), start, end, args.aspect_ratio, args.crop_mode, points, prefix.with_suffix(".ass") if args.burn_subtitles else None, ranges, crf=args.crf)
            clips.append(prefix.with_suffix(".mp4"))
            LOGGER.info("Rendered %s", clips[-1])
        LOGGER.info("Pipeline selesai")
        return 0
    except Exception:
        LOGGER.exception("Pipeline gagal")
        print("ERROR: pipeline gagal; lihat execution.log untuk detail.", file=sys.stderr)
        return 2


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "download":
        return _run_download(args)
    return _run_pipeline(args, parser)


if __name__ == "__main__":
    raise SystemExit(main())
