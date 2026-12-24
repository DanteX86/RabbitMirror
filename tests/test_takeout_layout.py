"""The Takeout page layout, as opposed to the simplified one in other fixtures."""

from pathlib import Path

from rabbitmirror.parser import HistoryParser

FIXTURE = Path(__file__).parent / "fixtures/takeout_layout.html"
DATES = {
    "plain": "2023-12-15T14:30:45",
    "narrow-space": "2023-12-14T09:05:06",
    "no-channel": "2023-12-13T23:59:59",
    "side-link": "2023-12-12T13:00:00",
}


def test_dates_and_channels_are_read_from_the_body_cell():
    entries = HistoryParser(str(FIXTURE)).parse().entries

    assert {e["title"]: e["timestamp"] for e in entries} == DATES
    assert {e["title"] for e in entries if "channel" not in e} == {"no-channel"}


def test_side_cells_are_not_counted_as_records():
    result = HistoryParser(str(FIXTURE)).parse()

    assert result.total_entries == 6
    assert result.successful_entries == 4
    # One unreadable date, and one removed video that has no link to parse.
    assert result.failed_entries == 2


def test_unreadable_date_keeps_its_original_text():
    (excluded,) = HistoryParser(str(FIXTURE)).parse().excluded_entries

    assert excluded["title"] == "unreadable-date"
    assert excluded["timestamp_raw"] == "15 déc. 2023, 14:30:45 UTC"
    assert excluded["exclusion_reason"] == "invalid_timestamp"


def test_fallback_parser_reads_the_same_layout():
    parser = HistoryParser(str(FIXTURE))

    entries = parser._parse_with_fallback()

    assert {e["title"]: e["timestamp"] for e in entries} == DATES
    assert [e["title"] for e in parser.excluded_entries] == ["unreadable-date"]
