"""Evidence-level regressions for synthetic YouTube HTML timestamps."""

from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import pytest

from rabbitmirror.exceptions import ParsingError
from rabbitmirror.parser import HistoryParser
from rabbitmirror.parsers import ParserConfig
from rabbitmirror.parsers.youtube_parser import YouTubeParser

FIXTURE = Path(__file__).parent / "fixtures" / "timestamp_provenance.html"


def parse_at(clock):
    class FrozenDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return clock if tz is None else clock.astimezone(tz)

    with (
        patch("rabbitmirror.parsers.youtube_parser.datetime", FrozenDateTime),
        patch("rabbitmirror.parsers.base_parser.datetime", FrozenDateTime),
    ):
        return HistoryParser(str(FIXTURE)).parse()


def test_html_results_are_independent_of_processing_clock():
    first = parse_at(datetime(2026, 1, 1, 10))
    second = parse_at(datetime(2026, 1, 2, 11))

    assert first.entries == second.entries
    assert first.excluded_entries == second.excluded_entries
    assert first.date_range == second.date_range
    assert first.warnings == second.warnings
    assert first.total_entries == 11
    assert first.successful_entries == 7
    assert first.failed_entries == 4
    assert first.success_rate == pytest.approx(7 / 11)
    assert first.date_range == {
        "start": "2023-12-15T14:30:45",
        "end": "2023-12-15T22:30:45",
    }


def test_html_retains_excluded_raw_records_and_reasons():
    result = HistoryParser(str(FIXTURE)).parse()
    excluded = {entry["title"]: entry for entry in result.excluded_entries}
    assert set(excluded) == {"missing", "empty", "unknown", "invalid"}
    assert excluded["missing"]["timestamp_raw"] is None
    # BeautifulSoup normalizes the blank text node, but its value is not replaced
    # by an invented sentinel, event time, or processing clock.
    assert excluded["empty"]["timestamp_raw"].strip() == ""
    assert excluded["unknown"]["timestamp_raw"] == "Unknown"
    assert excluded["invalid"]["timestamp_raw"] == "not a timestamp"
    for title, entry in excluded.items():
        assert entry["timestamp"] is None
        assert entry["timestamp_utc"] is None
        status = "invalid" if title == "invalid" else "missing"
        assert entry["timestamp_status"] == status
        assert entry["exclusion_reason"] == f"{status}_timestamp"
    assert any("Excluded 4" in message for message in result.warnings)


def test_explicit_offsets_resolve_equivalent_instants_without_changing_wall_time():
    entries = {
        entry["title"]: entry for entry in HistoryParser(str(FIXTURE)).parse().entries
    }
    assert entries["iso-offset"]["timestamp"] == "2023-12-15T14:30:45"
    assert entries["iso-offset"]["timestamp_timezone"] == "-08:00"
    assert entries["iso-offset"]["timestamp_utc"] == entries["iso-z"]["timestamp_utc"]
    assert entries["iso-z"]["timestamp_utc"] == "2023-12-15T22:30:45+00:00"
    assert entries["numeric-offset"]["timestamp_utc"] == "2023-12-15T09:00:45+00:00"
    assert entries["gmt"]["timestamp_utc"] == "2023-12-15T14:30:45+00:00"


def test_abbreviations_and_naive_times_do_not_acquire_an_invented_offset():
    entries = {
        entry["title"]: entry for entry in HistoryParser(str(FIXTURE)).parse().entries
    }
    for title in ("pst", "cst"):
        assert entries[title]["timestamp_timezone"] == title.upper()
        assert entries[title]["timestamp_timezone_status"] == "unresolved_abbreviation"
        assert entries[title]["timestamp_utc"] is None
    assert entries["naive"]["timestamp_timezone_status"] == "unspecified"
    assert entries["naive"]["timestamp_utc"] is None


def test_compact_numeric_iso_offset_is_supported_consistently():
    fields = YouTubeParser(ParserConfig(file_path="unused.html"))._timestamp_fields(
        "2023-12-15T14:30:45+0530"
    )
    assert fields["timestamp_timezone"] == "+0530"
    assert fields["timestamp_utc"] == "2023-12-15T09:00:45+00:00"


@pytest.mark.parametrize("fraction", ["1", "12", "123", "1234", "12345", "123456"])
def test_fractional_seconds_and_compact_zero_offset_preserve_instant(fraction):
    value = f"2023-12-15T14:30:45.{fraction}+0000"
    fields = YouTubeParser(ParserConfig(file_path="unused.html"))._timestamp_fields(
        value
    )
    assert fields["timestamp_raw"] == value
    assert fields["timestamp_timezone"] == "+0000"
    assert fields["timestamp_precision"] == "subsecond"
    assert fields["timestamp_utc"] == (
        f"2023-12-15T14:30:45.{fraction.ljust(6, '0')}+00:00"
    )


@pytest.mark.parametrize("value", [None, "", " ", "Unknown", " unknown "])
def test_missing_timestamp_has_no_event_time(value):
    fields = YouTubeParser(ParserConfig(file_path="unused.html"))._timestamp_fields(
        value
    )
    assert fields["timestamp"] is None
    assert fields["timestamp_raw"] == value
    assert fields["timestamp_status"] == "missing"


@pytest.mark.parametrize(
    "value",
    [
        "nonsense",
        "2023-02-30T14:30:45",
        "2023-12-15T14:30:45+25:00",
        "2023-12-15T14:30:45+01:99",
        "Dec 15, 2023, 2:30:45 PM +2500",
        "0001-01-01T00:00:00+01:00",
        "9999-12-31T23:59:59-01:00",
    ],
)
def test_invalid_timestamp_has_no_event_time(value):
    fields = YouTubeParser(ParserConfig(file_path="unused.html"))._timestamp_fields(
        value
    )
    assert fields["timestamp"] is None
    assert fields["timestamp_status"] == "invalid"


@pytest.mark.parametrize(
    "value,precision,expected",
    [
        ("2023-12-15", "date", "2023-12-15T00:00:00"),
        ("2023-12-15T14:30", "minute", "2023-12-15T14:30:00"),
        ("2023-12-15T14:30:45.123456+00:00", "subsecond", "2023-12-15T14:30:45.123456"),
    ],
)
def test_timestamp_precision_is_explicit(value, precision, expected):
    fields = YouTubeParser(ParserConfig(file_path="unused.html"))._timestamp_fields(
        value
    )
    assert fields["timestamp"] == expected
    assert fields["timestamp_precision"] == precision


def test_strict_mode_rejects_missing_timestamps():
    parser = YouTubeParser(ParserConfig(file_path=FIXTURE, skip_invalid_entries=False))
    with pytest.raises(ParsingError, match="missing timestamp"):
        parser.parse()


def test_all_unusable_timestamps_retain_evidence_without_a_date_range(tmp_path):
    path = tmp_path / "undated.html"
    path.write_text(
        "<html><body>"
        '<div class="content-cell"><a href="/1">Absent</a></div>'
        '<div class="content-cell"><a href="/2">Unknown</a>'
        '<div class="mdl-typography--caption">Unknown</div></div>'
        '<div class="content-cell"><a href="/3">Malformed</a>'
        '<div class="mdl-typography--caption">bad value</div></div>'
        "</body></html>",
        encoding="utf-8",
    )
    result = HistoryParser(str(path)).parse()
    assert result.entries == []
    assert result.date_range is None
    assert (
        result.total_entries
        == result.failed_entries
        == len(result.excluded_entries)
        == 3
    )
    assert result.successful_entries == 0
    assert result.success_rate == 0
    assert [entry["timestamp_raw"] for entry in result.excluded_entries] == [
        None,
        "Unknown",
        "bad value",
    ]
    assert [entry["exclusion_reason"] for entry in result.excluded_entries] == [
        "missing_timestamp",
        "missing_timestamp",
        "invalid_timestamp",
    ]
    assert result.warnings == [
        "Excluded 3 entries with missing or invalid event timestamps; "
        "original records are in excluded_entries."
    ]


@pytest.mark.parametrize("zone", ["UTC", "GMT", "+0000"])
def test_date_only_with_zone_retains_date_precision_and_warns(tmp_path, zone):
    path = tmp_path / "date-only.html"
    path.write_text(
        '<html><div class="content-cell"><a href="/1">Date-only</a>'
        f'<div class="mdl-typography--caption">2023-12-15 {zone}</div></div></html>',
        encoding="utf-8",
    )
    result = HistoryParser(str(path)).parse()
    assert result.entries[0]["timestamp_precision"] == "date"
    assert result.entries[0]["timestamp_timezone"] == zone
    assert result.entries[0]["timestamp_utc"] == "2023-12-15T00:00:00+00:00"
    assert any("not an observed time of day" in message for message in result.warnings)


def test_legacy_fallback_also_retains_exclusions_without_clock_values():
    parser = HistoryParser(str(FIXTURE))
    entries = parser._parse_with_fallback()
    assert len(entries) == 7
    assert len(parser.excluded_entries) == 4
    assert all(entry["timestamp"] is None for entry in parser.excluded_entries)
    assert all(entry["timestamp"].startswith("2023-") for entry in entries)


def test_timestamp_clock_is_not_inferred_to_be_video_duration():
    result = HistoryParser(str(FIXTURE)).parse()
    assert all("duration" not in entry for entry in result.entries)
    assert all("duration_seconds" not in entry for entry in result.entries)


def test_explicit_duration_metadata_is_retained():
    parser = YouTubeParser(ParserConfig(file_path="unused.html"))
    soup = parser._parse_file_content(
        '<div class="content-cell"><a href="/u">Tutorial 10:00</a>'
        '<div class="mdl-typography--caption">2023-12-15T14:30:45</div>'
        '<span class="video-duration">9:22</span></div>'
    )
    entry = parser._parse_entry(soup.select_one(".content-cell"))
    assert entry["duration"] == "9:22"
    assert entry["duration_seconds"] == 562
