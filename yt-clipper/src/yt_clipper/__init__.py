"""yt-clipper: unduh video YouTube dengan dukungan login cookie."""

from .downloader import DownloadError, DownloadResult, download_video

__all__ = ["DownloadError", "DownloadResult", "download_video"]
__version__ = "0.1.0"
