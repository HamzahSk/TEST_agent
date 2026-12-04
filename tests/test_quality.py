from ai_shorts_studio.core.models import Scene
from ai_shorts_studio.quality.validator import validate_subtitle_overflow


def test_subtitle_overflow_is_reported():
    scene = Scene("scene_01", "title", "x" * 300, 4, "hero", "zoom", "#75F2D1", subtitle="x" * 300)
    assert validate_subtitle_overflow([scene])
