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


def test_planner_preserves_all_narration():
    script = ManualScriptProvider().generate('Tes', 45, '\n'.join(f'Kalimat nomor {i}.' for i in range(10)))
    scenes = ScenePlanner().plan(script, 45)
    assert [s.text for s in scenes] == [s.text for s in script.segments]


def test_editable_scene_timeline_rejects_mismatch(tmp_path):
    import pytest
    from ai_shorts_studio.content.scene_planner import load_scenes
    path = tmp_path / 'scenes.json'
    script = ManualScriptProvider().generate('Tes', 30, 'Pembuka. Penutup.')
    ScenePlanner().plan(script, 30, path)
    assert len(load_scenes(path, 30)) == 2
    with pytest.raises(ValueError, match='Total durasi'):
        load_scenes(path, 45)
