from pathlib import Path
from urllib.parse import urlparse


def download(url, directory):
    from yt_dlp import YoutubeDL
    host = (urlparse(url).hostname or '').lower()
    if host not in {'youtube.com', 'www.youtube.com', 'm.youtube.com', 'youtu.be', 'music.youtube.com'}:
        raise ValueError('URL harus berasal dari YouTube')
    options = dict(format='bestvideo[height<=1080]+bestaudio/best[height<=1080]',
                   merge_output_format='mp4', noplaylist=True,
                   outtmpl=str(Path(directory) / 'source.%(ext)s'))
    try:
        with YoutubeDL(options) as ydl:
            info = ydl.extract_info(url, download=True)
            path = Path(ydl.prepare_filename(info))
            return path.with_suffix('.mp4') if path.with_suffix('.mp4').exists() else path
    except Exception as exc:
        raise RuntimeError(f'Unduhan gagal (URL, pembatasan wilayah, atau format): {exc}') from exc
