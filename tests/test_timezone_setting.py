"""Summer times in Takeout files that use winter time all year."""

import json
import os

import pytest
from click.testing import CliRunner

from rabbitmirror.cli import cli
from rabbitmirror.exceptions import ParsingError
from rabbitmirror.parser import HistoryParser
from rabbitmirror.parsers import ParserConfig
from rabbitmirror.parsers.youtube_parser import TIMEZONE_VARIABLE, YouTubeParser

SUMMER = "Jul 1, 2025, 11:30:00 PM EST"


@pytest.fixture(autouse=True)
def no_timezone(monkeypatch):
    monkeypatch.delenv(TIMEZONE_VARIABLE, raising=False)


@pytest.fixture
def history(tmp_path):
    path = tmp_path / "watch-history.html"
    path.write_text(
        '<div class="content-cell">Watched <a href="https://www.youtube.com/watch?'
        f'v=abcdefghijk">Video</a><br>{SUMMER}</div>',
        encoding="utf-8",
    )
    return str(path)


def fields(raw):
    return YouTubeParser(ParserConfig("unused.html"))._timestamp_fields(raw)


@pytest.mark.parametrize(
    "zone, raw, local, utc",
    [
        # The summer clock is an hour early, which can also change the date.
        ("America/New_York", SUMMER, "2025-07-02T00:30:00", "2025-07-02T04:30:00"),
        (
            "America/New_York",
            "Jan 1, 2025, 3:00:00 PM EST",
            "2025-01-01T15:00:00",
            "2025-01-01T20:00:00",
        ),
        # 2:30 AM does not exist on this date in Eastern daylight time.
        (
            "America/New_York",
            "Mar 9, 2025, 2:30:00 AM EST",
            "2025-03-09T03:30:00",
            "2025-03-09T07:30:00",
        ),
        # A correct summer label is not shifted.
        (
            "America/New_York",
            "Jul 1, 2025, 3:00:00 PM EDT",
            "2025-07-01T15:00:00",
            "2025-07-01T19:00:00",
        ),
        (
            "America/New_York",
            "Jul 1, 2025, 3:00:00 PM UTC",
            "2025-07-01T11:00:00",
            "2025-07-01T15:00:00",
        ),
        # Arizona uses winter time all year, so its label is already right.
        (
            "America/Phoenix",
            "Jul 1, 2025, 3:00:00 PM MST",
            "2025-07-01T15:00:00",
            "2025-07-01T22:00:00",
        ),
    ],
)
def test_times_are_converted_to_the_set_zone(monkeypatch, zone, raw, local, utc):
    monkeypatch.setenv(TIMEZONE_VARIABLE, zone)

    result = fields(raw)

    assert result["timestamp"] == local
    assert result["timestamp_utc"] == f"{utc}+00:00"
    assert result["timestamp_raw"] == raw


def test_label_from_another_zone_stays_unresolved(monkeypatch):
    monkeypatch.setenv(TIMEZONE_VARIABLE, "America/New_York")

    result = fields("Jul 1, 2025, 3:00:00 PM PST")

    assert result["timestamp"] == "2025-07-01T15:00:00"
    assert result["timestamp_utc"] is None
    assert result["timestamp_timezone_status"] == "unresolved_abbreviation"


def test_without_the_setting_times_are_unchanged_and_explained(history):
    result = HistoryParser(history).parse()

    assert result.entries[0]["timestamp"] == "2025-07-01T23:30:00"
    assert result.entries[0]["timestamp_utc"] is None
    assert any("--timezone America/New_York" in w for w in result.warnings)


def test_command_line_option_applies_only_to_that_run(history, tmp_path):
    output = tmp_path / "parsed.json"

    result = CliRunner().invoke(
        cli,
        ["--timezone", "America/New_York", "process", "parse", history]
        + ["--output", str(output)],
    )

    assert result.exit_code == 0, result.output
    (entry,) = json.loads(output.read_text(encoding="utf-8"))["entries"]
    assert entry["timestamp"] == "2025-07-02T00:30:00"
    assert entry["timestamp_timezone_status"] == "resolved_by_setting"
    assert "converted to America/New_York" in result.stderr
    assert "hour early" not in result.stderr
    assert TIMEZONE_VARIABLE not in os.environ


def test_unknown_zone_is_refused(history, monkeypatch):
    result = CliRunner().invoke(
        cli, ["--timezone", "Mars", "process", "parse", history]
    )
    assert result.exit_code == 2
    assert "Unknown time zone 'Mars'" in result.stderr

    monkeypatch.setenv(TIMEZONE_VARIABLE, "Mars")
    with pytest.raises(ParsingError, match="Unknown time zone 'Mars'"):
        HistoryParser(history).parse()
