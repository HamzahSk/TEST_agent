import stat

import pytest

from yt_clipper.cookies import (
    CookieError,
    cookie_names,
    extract_cookie_header,
    is_netscape_cookie_file,
    normalize_cookie_text,
    resolve_cookie_file,
    to_netscape,
)

JS_SNIPPET = "xhr.setRequestHeader('Cookie', 'VISITOR_INFO1_LIVE=abc; SID=xyz');"


def test_extracts_header_from_js_snippet():
    assert extract_cookie_header(JS_SNIPPET) == "VISITOR_INFO1_LIVE=abc; SID=xyz"


def test_extracts_header_from_cookie_prefix():
    assert extract_cookie_header("Cookie: SID=abc; HSID=def") == "SID=abc; HSID=def"


def test_extracts_header_from_document_cookie():
    assert extract_cookie_header('document.cookie = "SID=abc; HSID=def";') == (
        "SID=abc; HSID=def"
    )


def test_netscape_output_has_seven_columns():
    text = to_netscape([("SID", "abc"), ("HSID", "def")])
    lines = [line for line in text.splitlines() if line and not line.startswith("#")]

    assert len(lines) == 2
    fields = lines[0].split("\t")
    assert len(fields) == 7
    assert fields[0] == ".youtube.com"
    assert fields[1] == "TRUE"
    assert fields[2] == "/"
    assert fields[3] == "TRUE"
    assert int(fields[4]) > 2_000_000_000
    assert fields[5] == "SID"
    assert fields[6] == "abc"


def test_normalize_js_snippet_produces_cookie_file():
    text = normalize_cookie_text(JS_SNIPPET)

    assert cookie_names(text) == ["SID", "VISITOR_INFO1_LIVE"]
    assert ".youtube.com\tTRUE\t/\tTRUE\t" in text
    assert "# Netscape HTTP Cookie File" in text


def test_netscape_input_is_kept_as_is():
    original = (
        "# Netscape HTTP Cookie File\n"
        ".youtube.com\tTRUE\t/\tTRUE\t2147483647\tSID\tabc\n"
    )
    assert is_netscape_cookie_file(original)
    assert normalize_cookie_text(original) == original


def test_empty_cookie_is_rejected():
    with pytest.raises(CookieError):
        normalize_cookie_text("   ")


def test_invalid_cookie_name_is_rejected():
    with pytest.raises(CookieError):
        to_netscape([("bad name", "value")])


def test_resolve_cookie_file_from_inline_env(monkeypatch, tmp_path):
    monkeypatch.setenv("YTDLP_COOKIES", "SID=from-secret; HSID=other")
    monkeypatch.delenv("YTDLP_COOKIES_FILE", raising=False)

    path = resolve_cookie_file(directory=tmp_path)

    assert path is not None
    body = path.read_text(encoding="utf-8")
    assert "SID\tfrom-secret" in body
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_resolve_cookie_file_returns_none_without_cookies(monkeypatch):
    monkeypatch.delenv("YTDLP_COOKIES", raising=False)
    monkeypatch.delenv("YTDLP_COOKIES_FILE", raising=False)

    assert resolve_cookie_file() is None


def test_resolve_cookie_file_rejects_missing_path():
    with pytest.raises(CookieError):
        resolve_cookie_file("/nonexistent/yt-cookies.txt")
