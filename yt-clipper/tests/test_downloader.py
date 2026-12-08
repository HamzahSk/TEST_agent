import sys
import types

import pytest

from yt_clipper import downloader
from yt_clipper.downloader import (
    DownloadResult,
    DownloadError,
    explain_failure,
    format_selector,
    is_auth_error,
)


def test_format_selector_caps_requested_height():
    selector = format_selector(1080)

    assert "[height<=1080]" in selector
    assert "[height<=2160]" not in selector


def test_format_selector_clamps_extreme_values():
    assert "[height<=144]" in format_selector(10)
    assert "[height<=2160]" in format_selector(99_999)


@pytest.mark.parametrize(
    "message",
    [
        "ERROR: [youtube] abc: Sign in to confirm you're not a bot. Use --cookies-from-browser",
        "ERROR: HTTP Error 403: Forbidden",
        "ERROR: Private video. Sign in if you've been granted access",
        "ERROR: This video is members-only",
    ],
)
def test_auth_errors_are_detected(message):
    assert is_auth_error(message)


def test_regular_errors_are_not_treated_as_auth_errors():
    assert not is_auth_error("ERROR: No space left on device")


def test_explain_failure_points_to_secret_when_cookies_missing():
    message = explain_failure("Sign in to confirm you're not a bot", cookies_used=False)

    assert "YTDLP_COOKIES" in message


def test_explain_failure_reports_stale_cookies():
    message = explain_failure("Sign in to confirm you're not a bot", cookies_used=True)

    assert "kedaluwarsa" in message


def test_empty_url_is_rejected(tmp_path):
    with pytest.raises(DownloadError):
        downloader.download_video("   ", tmp_path)


@pytest.mark.parametrize(
    "url",
    ["https://example.com/video", "ftp://youtube.com/video", "https://youtu.be.example/video"],
)
def test_non_youtube_url_is_rejected(tmp_path, url):
    with pytest.raises(DownloadError, match="URL harus berasal dari YouTube"):
        downloader.download_video(url, tmp_path)


def test_browser_cookie_spec_is_forwarded(tmp_path, monkeypatch):
    captured = {}

    class FakeYoutubeDL:
        def __init__(self, options):
            captured.update(options)

        def __enter__(self):
            return self

        def __exit__(self, *exc_info):
            return False

        def extract_info(self, url, download=True):
            return {"id": "abc", "title": "Contoh", "ext": "mp4"}

        def prepare_filename(self, info):
            path = tmp_path / "source.mp4"
            path.write_bytes(b"stub")
            return str(path)

    fake_module = types.ModuleType("yt_dlp")
    fake_module.YoutubeDL = FakeYoutubeDL
    monkeypatch.setitem(sys.modules, "yt_dlp", fake_module)
    result = downloader.download_video(
        "https://www.youtube.com/watch?v=abc",
        tmp_path,
        cookies_from_browser="chrome:Profile 1:gnomekeyring",
    )
    assert captured["cookiesfrombrowser"] == ("chrome", "Profile 1", "gnomekeyring")
    assert result.cookies_used is True


def test_cookie_file_and_browser_are_mutually_exclusive(tmp_path):
    cookie_file = tmp_path / "cookies.txt"
    cookie_file.write_text("# Netscape HTTP Cookie File\n", encoding="utf-8")
    with pytest.raises(DownloadError, match="jangan keduanya"):
        downloader.download_video(
            "https://youtu.be/abc",
            tmp_path,
            cookies_file=cookie_file,
            cookies_from_browser="chrome",
        )


def test_missing_cookie_file_is_rejected_before_import(tmp_path):
    with pytest.raises(DownloadError, match="File cookie"):
        downloader.download_video(
            "https://youtu.be/abc", tmp_path, cookies_file=tmp_path / "missing.txt"
        )


def test_cookie_file_is_forwarded_to_yt_dlp(tmp_path, monkeypatch):
    captured = {}

    class FakeYoutubeDL:
        def __init__(self, options):
            captured.update(options)

        def __enter__(self):
            return self

        def __exit__(self, *exc_info):
            return False

        def extract_info(self, url, download=True):
            return {
                "id": "abc",
                "title": "Contoh",
                "duration": 12,
                "width": 1920,
                "height": 1080,
                "ext": "mp4",
            }

        def prepare_filename(self, info):
            path = tmp_path / "source.mp4"
            path.write_bytes(b"stub")
            return str(path)

    fake_module = types.ModuleType("yt_dlp")
    fake_module.YoutubeDL = FakeYoutubeDL
    monkeypatch.setitem(sys.modules, "yt_dlp", fake_module)

    cookie_file = tmp_path / "yt-cookies.txt"
    cookie_file.write_text("# Netscape HTTP Cookie File\n", encoding="utf-8")

    result = downloader.download_video(
        "https://youtu.be/abc", tmp_path, cookies_file=cookie_file, max_height=720
    )

    assert isinstance(result, DownloadResult)
    assert captured["cookiefile"] == str(cookie_file)
    assert "[height<=720]" in captured["format"]
    assert result.path.name == "source.mp4"
    assert result.cookies_used is True
    assert result.height == 1080
    assert result.duration == 12.0


def test_download_failure_is_wrapped_with_hint(tmp_path, monkeypatch):
    class FailingYoutubeDL:
        def __init__(self, options):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc_info):
            return False

        def extract_info(self, url, download=True):
            raise RuntimeError("ERROR: Sign in to confirm you're not a bot")

    fake_module = types.ModuleType("yt_dlp")
    fake_module.YoutubeDL = FailingYoutubeDL
    monkeypatch.setitem(sys.modules, "yt_dlp", fake_module)

    with pytest.raises(DownloadError, match="YTDLP_COOKIES"):
        downloader.download_video("https://youtu.be/abc", tmp_path)
