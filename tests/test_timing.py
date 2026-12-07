from ai_shorts_studio.audio.subtitles import segment_cues, write_srt
from ai_shorts_studio.core.models import Scene
from ai_shorts_studio.content.scene_planner import load_scenes
import json
import pytest


def test_subtitles_stop_before_padded_silence(tmp_path):
    scene = Scene('s', 'abstract', 'Satu dua tiga empat lima enam tujuh delapan sembilan.', 10, 'split', 'zoom', '#75F2D1')
    segment_cues(scene, 4)
    cues = scene.data['subtitle_cues']
    assert len(cues) == 2
    assert cues[0]['end'] == cues[1]['start']
    assert abs(cues[-1]['end'] - 4) < 1e-8
    path = tmp_path / 'sub.srt'
    write_srt([scene], path)
    assert '00:00:04,000' in path.read_text()


def test_chart_requires_source(tmp_path):
    scene = Scene('s', 'chart', 'Data', 30, 'chart', 'bars', '#75F2D1', data={'items': [{'label': 'A', 'value': 10}]})
    path = tmp_path / 'scenes.json'
    path.write_text(json.dumps([scene.to_dict()]))
    with pytest.raises(ValueError, match='source'):
        load_scenes(path, 30)
    scene.data['source'] = 'Pengukuran penulis'
    path.write_text(json.dumps([scene.to_dict()]))
    assert load_scenes(path, 30)
