"""Real offline boundaries; skip only when system executables are unavailable."""
import shutil
import wave

import pytest

from ai_shorts_studio.audio.tts import VoiceGenerator
from ai_shorts_studio.content.providers import ManualScriptProvider
from ai_shorts_studio.content.scene_planner import ScenePlanner
from ai_shorts_studio.assets.manager import AssetManager


@pytest.mark.skipif(not shutil.which('ffmpeg') or not (shutil.which('espeak-ng') or shutil.which('espeak')), reason='Requires local TTS and FFmpeg')
def test_narration_fits_each_scene_without_cutting_words(tmp_path):
    script = ManualScriptProvider().generate('Tes', 30, 'Ini pengujian narasi bahasa Indonesia. Kalimat kedua harus berada pada scene kedua.')
    scenes = ScenePlanner().plan(script, 30)
    plan = VoiceGenerator(tmp_path).generate(script, scenes, 30)
    with wave.open(str(plan.narration_path)) as audio:
        assert abs(audio.getnframes() / audio.getframerate() - 30) < 0.01
    for scene in scenes:
        with wave.open(str(tmp_path / f'{scene.id}.wav')) as audio:
            assert abs(audio.getnframes() / audio.getframerate() - scene.duration) < 0.01
    assert plan.provider == 'espeak'


def test_asset_metadata_required_and_duplicates_reused(tmp_path):
    from PIL import Image
    image = tmp_path / 'original.png'
    Image.new('RGB', (10, 10), 'navy').save(image)
    manager = AssetManager(tmp_path / 'cache')
    with pytest.raises(ValueError, match='source_url'):
        manager.register(image, kind='image', source_url='', license='')
    first = manager.register(image, kind='image', source_url='local:original', license='CC0')
    assert manager.register(image, kind='image', source_url='local:copy', license='CC0') == first
    assert len(manager.records) == 1

@pytest.mark.skipif(not shutil.which('ffmpeg'), reason='Requires FFmpeg')
def test_supplied_audio_is_decoded_and_padded(tmp_path, caplog):
    from ai_shorts_studio.audio.synth import ambient_music
    import subprocess
    source = tmp_path / 'source.wav'
    ambient_music(1, source)
    mp3 = tmp_path / 'source.mp3'
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(source), str(mp3)], check=True)
    script = ManualScriptProvider().generate('Tes', 30, 'Narasi eksternal untuk diuji.')
    scenes = ScenePlanner().plan(script, 30)
    plan = VoiceGenerator(tmp_path / 'audio').generate(script, scenes, 30, mp3)
    with wave.open(str(plan.narration_path)) as stream:
        assert abs(stream.getnframes() / stream.getframerate() - 30) < 0.01
    assert 'selisih' in caplog.text
    assert scenes[0].data['subtitle_cues'][-1]['end'] <= 1.1
