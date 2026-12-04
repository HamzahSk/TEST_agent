from ai_shorts_studio.audio.synth import ambient_music


def test_music_is_nonempty(tmp_path):
    path = tmp_path / "music.wav"
    ambient_music(1, path)
    assert path.stat().st_size > 44
