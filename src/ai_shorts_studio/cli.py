"""Command line entry point for local and GitHub Actions runs."""

from __future__ import annotations

import argparse
import logging
import os
from pathlib import Path

from ai_shorts_studio.content.providers import ManualScriptProvider, OpenAICompatibleProvider
from ai_shorts_studio.core.config import StudioConfig
from ai_shorts_studio.core.errors import StudioError
from ai_shorts_studio.core.models import ProjectPaths
from ai_shorts_studio.core.pipeline import PipelineRunner


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="AI Shorts Studio — Indonesian vertical short-video pipeline")
    parser.add_argument("--topic", required=True, help="Topik video dalam bahasa Indonesia")
    parser.add_argument("--duration", type=float, default=45, help="Durasi target, 30–60 detik (default: 45)")
    parser.add_argument("--visual-theme", default="cinematic-neon", help="Tema visual")
    parser.add_argument("--voice", default="id", help="Voice identifier; Piper menggunakan model yang dikonfigurasi")
    parser.add_argument("--script", help="Naskah manual atau JSON segments")
    parser.add_argument("--scenes-file", type=Path, help="Timeline scene JSON yang sudah diedit")
    parser.add_argument("--script-file", type=Path, help="File teks/JSON naskah manual")
    parser.add_argument("--provider", choices=["manual", "remote"], default="manual")
    parser.add_argument("--narration", type=Path, help="WAV/MP3 narasi pengguna (opsional)")
    parser.add_argument("--whisper-model", help="Refinement opsional, membutuhkan openai-whisper dan model lokal")
    parser.add_argument("--piper-model", type=Path, help="Path model Piper bahasa Indonesia (opsional)")
    parser.add_argument("--remote-assets", action="store_true", help="Cari Wikimedia; Pexels hanya dengan PEXELS_API_KEY")
    parser.add_argument("--work-dir", type=Path, default=Path("work"))
    parser.add_argument("--output-dir", type=Path, default=Path("output"))
    parser.add_argument("--fps", type=int, default=24)
    parser.add_argument("--bitrate", default="6M")
    parser.add_argument("--crf", type=int, default=21)
    parser.add_argument("--ffmpeg", default="ffmpeg")
    parser.add_argument("--ffprobe", default="ffprobe")
    parser.add_argument("--verbose", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    script_text = args.script
    if args.script_file:
        script_text = args.script_file.read_text(encoding="utf-8")
    provider = ManualScriptProvider() if args.provider == "manual" else OpenAICompatibleProvider()
    config = StudioConfig(whisper_model=args.whisper_model, duration=args.duration, visual_theme=args.visual_theme, voice=args.voice, fps=args.fps,
                          ffmpeg_bin=args.ffmpeg, ffprobe_bin=args.ffprobe, bitrate=args.bitrate, crf=args.crf,
                          piper_model=args.piper_model or (Path(os.environ["PIPER_MODEL_PATH"]) if os.getenv("PIPER_MODEL_PATH") else None),
                          pexels_api_key=os.getenv("PEXELS_API_KEY"),
                          collect_remote_assets=args.remote_assets)
    root = Path.cwd()
    paths = ProjectPaths.create(root, str(args.work_dir))
    paths.output = args.output_dir if args.output_dir.is_absolute() else root / args.output_dir
    paths.output.mkdir(parents=True, exist_ok=True)
    try:
        result = PipelineRunner(config, paths, provider, verbose=args.verbose).run(args.topic, script_text, args.narration, args.scenes_file)
    except (StudioError, OSError, ValueError) as exc:
        logging.getLogger("ai_shorts_studio").error("Pipeline gagal: %s", exc)
        print(f"ERROR: {exc}")
        print(f"Log tersedia di {paths.logs / 'pipeline.log'}")
        return 1
    print(f"Video berhasil dibuat: {result.output_video}")
    print(f"Quality report: {paths.work / 'quality_report.json'}")
    print(f"Voice provider: {result.audio.provider}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
