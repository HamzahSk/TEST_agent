import json

from ai_shorts_studio.content.providers import ManualScriptProvider
from ai_shorts_studio.content.scene_planner import ScenePlanner


def test_manual_provider_and_scene_durations(tmp_path):
    script = ManualScriptProvider().generate("Produktivitas", 30, "Pembuka singkat. Fakta 25 persen. Tutup sekarang!")
    scenes = ScenePlanner().plan(script, 30, tmp_path / "scenes.json")
    assert len(scenes) == 3
    assert abs(sum(scene.duration for scene in scenes) - 30) < 0.01
    data = json.loads((tmp_path / "scenes.json").read_text())
    assert data[0]["layout"] == "hero"
    assert data[-1]["layout"] == "cta"


def test_default_script_is_complete():
    script = ManualScriptProvider().generate("Tidur", 45)
    assert len(script.segments) >= 5
    assert "Tidur" in script.text
