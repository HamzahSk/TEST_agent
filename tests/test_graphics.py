import shutil
import subprocess

import pytest
from PIL import Image

from ai_shorts_studio.core.models import Scene
from ai_shorts_studio.graphics.scene_renderer import FrameRenderer


@pytest.mark.skipif(not shutil.which('ffmpeg'), reason='Requires FFmpeg')
def test_image_and_video_backgrounds(tmp_path):
    image_path = tmp_path / 'background.png'
    Image.new('RGB', (1080, 1920), (20, 80, 120)).save(image_path)
    renderer = FrameRenderer()
    scene = Scene('scene_test', 'image', 'Visual Indonesia', 1, 'hero', 'zoom', '#75F2D1', asset_path=str(image_path))
    assert renderer.render_frame(scene, 0.5, 1, 1).size == (1080, 1920)
    video = tmp_path / 'background.mp4'
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-loop', '1', '-i', str(image_path), '-t', '1',
                    '-r', '2', '-threads', '2', '-pix_fmt', 'yuv420p', str(video)], check=True)
    scene.duration = 2
    scene.kind, scene.asset_path = 'video', str(video)
    renderer.prepare_video_assets([scene], tmp_path)
    assert len(renderer.asset_frames[str(video)]) == 48
    assert renderer.render_frame(scene, 0.5, 1, 1).size == (1080, 1920)
