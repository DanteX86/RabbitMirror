"""Tests for plain activity counts."""

import json
from datetime import datetime, timedelta

import pytest
from click.testing import CliRunner

from rabbitmirror.activity_counts import ActivityCounts
from rabbitmirror.cli import cli
from rabbitmirror.schema_validator import SchemaValidator

START = datetime(2025, 1, 6, 9, 0)  # a Monday


def record(minutes, title="A video", **fields):
    when = START + timedelta(minutes=minutes)
    return {"title": title, "timestamp": when.isoformat(), **fields}


def test_counts_known_history():
    result = ActivityCounts().count(
        [
            record(0, "One", channel="a"),
            record(4, "One", channel="a"),
            record(9, "Two", channel="b"),
            record(39, "One"),
            record(70, "Three", channel="b"),
        ]
    )

    assert result["records"] == 5
    assert result["unique_videos"] == 3
    assert result["repeat_views"] == 2
    assert result["back_to_back_repeats"] == 1
    assert result["most_repeated_videos"] == [{"title": "One", "views": 3}]
    # Only 0 -> 4 is under five minutes; a gap of exactly five is not rapid.
    assert result["rapid_starts"] == 1
    # A gap of exactly 30 minutes stays in the session; 31 starts a new one.
    assert result["sessions"] == 2
    assert result["largest_session_records"] == 4
    assert result["unique_channels"] == 2
    assert result["records_without_channel"] == 1
    assert result["records_by_hour"][9] == 4
    assert result["records_by_hour"][10] == 1
    assert result["records_by_weekday"] == [5, 0, 0, 0, 0, 0, 0]
    assert result["first_record"] == "2025-01-06T09:00:00"


def test_entry_order_does_not_matter():
    entries = [record(i * 7, f"Video {i % 3}") for i in range(12)]
    assert ActivityCounts().count(entries) == ActivityCounts().count(entries[::-1])


def test_video_id_identifies_a_video_before_its_title():
    result = ActivityCounts().count(
        [
            record(0, "Old title", video_id="x"),
            record(10, "New title", video_id="x"),
            record(20, "New title", video_id="y"),
        ]
    )
    assert result["unique_videos"] == 2
    assert result["back_to_back_repeats"] == 1


def test_records_without_a_video_are_not_repeats():
    result = ActivityCounts().count([record(0, None), record(1, ""), record(2, "It")])
    assert result["records_without_video"] == 2
    assert result["repeat_views"] == 0
    assert result["back_to_back_repeats"] == 0


def test_empty_history():
    result = ActivityCounts().count([])
    assert result["records"] == result["sessions"] == 0
    assert result["first_record"] is None
    assert sum(result["records_by_hour"]) == 0


def test_no_score_or_confidence():
    result = ActivityCounts().count([record(i) for i in range(20)])
    assert not [key for key in result if "score" in key or "confidence" in key]
    assert "not evidence" in result["interpretation"]


def test_result_matches_schema():
    result = ActivityCounts().count([record(0), record(1)])
    assert SchemaValidator().validate(result, "activity_counts") is True


@pytest.mark.parametrize("minutes", [0, -1])
def test_settings_must_be_positive(minutes):
    with pytest.raises(ValueError):
        ActivityCounts(rapid_minutes=minutes)
    with pytest.raises(ValueError):
        ActivityCounts(session_gap_minutes=minutes)


def test_missing_timestamp_is_an_error():
    with pytest.raises(ValueError):
        ActivityCounts().count([{"title": "No time"}])


@pytest.mark.parametrize("extra", [[], ["--threshold", "0.7"], ["-mc", "0.9"]])
def test_removed_command_explains_replacement(tmp_path, extra):
    output = tmp_path / "patterns.json"
    result = CliRunner().invoke(
        cli,
        ["analyze", "detect-patterns", "history.html", "-o", str(output), *extra],
    )
    assert result.exit_code != 0
    assert "activity-counts" in result.output
    assert not output.exists()


def test_command_options_reach_the_counts(tmp_path):
    output = tmp_path / "counts.json"
    result = CliRunner().invoke(
        cli,
        [
            "analyze",
            "activity-counts",
            "tests/fixtures/takeout_layout.html",
            "--rapid-minutes",
            "2.5",
            "--session-gap",
            "45",
            "--output",
            str(output),
        ],
    )
    assert result.exit_code == 0, result.output
    assert json.loads(output.read_text(encoding="utf-8"))["settings"] == {
        "rapid_minutes": 2.5,
        "session_gap_minutes": 45.0,
    }
