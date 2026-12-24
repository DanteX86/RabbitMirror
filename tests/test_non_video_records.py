"""Takeout lists community posts and Playables among the watched videos."""

import pytest
from click.testing import CliRunner

from rabbitmirror.cli import cli
from rabbitmirror.parser import HistoryParser
from rabbitmirror.parsers import ParserConfig
from rabbitmirror.parsers.youtube_parser import YouTubeParser

SITE = "https://www.youtube.com"
VIDEO = f"{SITE}/watch?v=abcdefghijk"
POST = f"{SITE}/post/UgkxABCDEFGHIJKLMNOP"
PLAYABLE = f"{SITE}/playables/UgkxZYXWVUTSRQPONM"
TIME = "Jul 1, 2025, 3:00:00 PM EST"


@pytest.fixture
def history(tmp_path):
    def write(*records):
        cells = "".join(
            f'<div class="content-cell">Watched <a href="{url}">{url}</a><br>{time}</div>'
            for url, time in records
        )
        path = tmp_path / "watch-history.html"
        path.write_text(f"<html><body>{cells}</body></html>", encoding="utf-8")
        return str(path)

    return write


def test_posts_and_playables_are_kept_but_not_counted_as_views(history):
    path = history((VIDEO, TIME), (POST, TIME), (PLAYABLE, TIME), (VIDEO, "no date"))

    result = HistoryParser(path).parse()

    assert [entry["url"] for entry in result.entries] == [VIDEO]
    assert [(e["url"], e["exclusion_reason"]) for e in result.excluded_entries] == [
        (POST, "not_a_video"),
        (PLAYABLE, "not_a_video"),
        (VIDEO, "invalid_timestamp"),
    ]
    assert result.excluded_entries[0]["timestamp"] == "2025-07-01T15:00:00"
    assert (result.total_entries, result.failed_entries) == (4, 3)
    assert any(w.startswith("Excluded 2 posts or Playables") for w in result.warnings)
    assert any(w.startswith("Excluded 1 entries with") for w in result.warnings)


def test_fallback_parser_excludes_them_too(history):
    parser = HistoryParser(history((VIDEO, TIME), (POST, TIME)))

    assert [entry["url"] for entry in parser._parse_with_fallback()] == [VIDEO]
    assert parser.excluded_entries[0]["exclusion_reason"] == "not_a_video"


def test_posts_are_not_errors_in_strict_mode(history):
    path = history((VIDEO, TIME), (POST, "no date"))

    result = YouTubeParser(ParserConfig(path, skip_invalid_entries=False)).parse()

    assert (len(result.entries), len(result.excluded_entries)) == (1, 1)


def test_command_line_gives_the_right_reason(history, tmp_path):
    path = history((VIDEO, TIME), (POST, TIME))
    output = str(tmp_path / "parsed.json")

    result = CliRunner().invoke(cli, ["process", "parse", path, "--output", output])

    assert result.exit_code == 0, result.output
    assert "Excluded 1 posts or Playables" in result.stderr
    assert "event times could not be established" not in result.stderr


@pytest.mark.parametrize(
    "url, is_video, video_id",
    [
        (VIDEO, True, "abcdefghijk"),
        (f"{SITE}/watch?list=PL1&v=abcdefghijk&t=5", True, "abcdefghijk"),
        ("https://youtu.be/abcdefghijk?si=x", True, "abcdefghijk"),
        ("https://music.youtube.com/watch?v=abcdefghijk", True, "abcdefghijk"),
        ("https://tv.youtube.com/watch/abcdefghijk", True, "abcdefghijk"),
        ("https://tv.youtube.com/watch/abcdefghijk?vp=x", True, "abcdefghijk"),
        (f"{SITE}/shorts/abcdefghijk", True, "abcdefghijk"),
        (f"{SITE}/live/abcdefghijk", True, "abcdefghijk"),
        (f"{SITE}/embed/abcdefghijk", True, "abcdefghijk"),
        (f"{SITE}/channel/UCabcdefghijklmnop", True, None),
        ("", True, None),
        (POST, False, None),
        (PLAYABLE, False, None),
        (f"{SITE}/playables", False, None),
        (f"{SITE}/channel/UCabcdefghijklmnop/community?lb=Ugkx", False, None),
        (f"{SITE}/watch?v=abcdefghijk&next=/x/community", True, "abcdefghijk"),
    ],
)
def test_links(url, is_video, video_id):
    parser = YouTubeParser(ParserConfig("unused.html"))

    assert parser.is_video_url(url) is is_video
    assert parser._extract_video_id(url) == video_id
