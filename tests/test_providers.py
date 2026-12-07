from unittest.mock import Mock, patch
import pytest
import requests
from ai_shorts_studio.content.providers import OpenAICompatibleProvider
from ai_shorts_studio.audio.tts import VoiceGenerator

@pytest.mark.parametrize('payload', [{}, {'choices': []}, {'choices': [{'message': {'content': ''}}]}])
def test_remote_malformed(payload):
    with patch('requests.post', return_value=Mock(json=lambda: payload)):
        with pytest.raises(RuntimeError, match='tidak valid'):
            OpenAICompatibleProvider('https://example.test', 'private').generate('Tes', 30)

def test_remote_success_and_timeout():
    provider = OpenAICompatibleProvider('https://example.test', 'private', 'model')
    with patch('requests.post', return_value=Mock(json=lambda: {'choices': [{'message': {'content': 'Kalimat Indonesia.'}}]})) as post:
        assert provider.generate('Tes', 30).source == 'remote'
        assert post.call_args.kwargs['timeout'] == 60
    with patch('requests.post', side_effect=requests.Timeout('private')):
        with pytest.raises(RuntimeError, match='Timeout') as error:
            provider.generate('Tes', 30)
        assert 'private' not in str(error.value)

def test_piper_requires_pair_and_reports_failure(tmp_path):
    model = tmp_path / 'id.onnx'
    model.write_bytes(b'mock model')
    generator = VoiceGenerator(tmp_path, model)
    with pytest.raises(Exception, match='pasangan'):
        generator._try_piper('Tes', tmp_path / 'out.wav')
    model.with_suffix('.onnx.json').write_text('{}')
    with patch('shutil.which', return_value='/bin/piper'), patch('subprocess.run', return_value=Mock(returncode=1, stderr=b'invalid model')):
        with pytest.raises(Exception, match='invalid model'):
            generator._try_piper('Tes', tmp_path / 'out.wav')
    def produce(*args, **kwargs):
        (tmp_path / 'out.wav').write_bytes(b'x' * 100)
        return Mock(returncode=0)
    with patch('shutil.which', return_value='/bin/piper'), patch('subprocess.run', side_effect=produce):
        assert generator._try_piper('Tes', tmp_path / 'out.wav')
