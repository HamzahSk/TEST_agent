"""Optional CairoSVG adapter for vector assets."""

from pathlib import Path


def svg_to_png(svg_path: Path, png_path: Path, width: int = 1080, height: int = 1920) -> Path:
    try:
        import cairosvg
    except ImportError as exc:
        raise RuntimeError("Install optional dependency cairosvg untuk SVG rendering") from exc
    cairosvg.svg2png(url=str(svg_path), write_to=str(png_path), output_width=width, output_height=height)
    return png_path
