from datetime import datetime, timedelta

import pytest

from rabbitmirror.activity_change import ActivityChange
from rabbitmirror.parser import HistoryParser

END = datetime(2026, 3, 1, 12)


def history(*groups):
    """Build records from (count, newest_day_ago, oldest_day_ago, channel)."""
    entries = []
    for count, newest, oldest, channel in groups:
        for i in range(count):
            age = newest + (oldest - newest) * i / max(count - 1, 1)
            entry = {"timestamp": (END - timedelta(days=age)).isoformat()}
            if channel:
                entry["channel"] = channel
            entries.append(entry)
    return entries


@pytest.mark.parametrize(
    "recent, previous, expected",
    [(10, 40, -0.75), (40, 10, 3.0), (20, 20, 0.0)],
)
def test_count_change_follows_activity(recent, previous, expected):
    """The retired score stayed near zero for all of these histories."""
    entries = history((recent, 0, 29, "a"), (previous, 31, 59, "a"), (1, 90, 90, "a"))
    result = ActivityChange(30).compare(entries)

    assert result["status"] == "compared"
    assert result["previous_window"]["records"] == previous
    assert result["recent_window"]["records"] == recent
    assert result["record_count_change"] == pytest.approx(expected)
    assert result["entries_outside_windows"] == 1


def test_period_length_changes_the_comparison():
    entries = history((14, 0, 6, "a"), (7, 8, 13, "a"), (60, 15, 80, "a"))
    assert ActivityChange(7).compare(entries)["record_count_change"] == 1.0
    assert ActivityChange(30).compare(entries)["record_count_change"] != 1.0


def test_channel_switch_is_reported_without_a_suppression_claim():
    entries = history((20, 0, 29, "cooking"), (20, 31, 59, "music"), (1, 90, 90, "x"))
    result = ActivityChange(30).compare(entries)

    assert result["record_count_change"] == 0.0
    assert {c["channel"]: c["change"] for c in result["channel_share_changes"]} == {
        "cooking": 1.0,
        "music": -1.0,
    }
    assert "cannot show suppression" in result["interpretation"]
    assert not any("suppression" in key for key in result)


def test_missing_channels_are_counted_not_treated_as_a_channel():
    entries = history(
        (5, 0, 20, None), (5, 0, 20, "a"), (4, 31, 50, "a"), (1, 90, 90, "a")
    )
    result = ActivityChange(30).compare(entries)
    assert result["recent_window"]["records_without_channel"] == 5
    assert [c["channel"] for c in result["channel_share_changes"]] == ["a"]

    unlabelled = history((5, 0, 20, None), (5, 31, 50, None), (1, 90, 90, None))
    assert ActivityChange(30).compare(unlabelled)["channel_share_changes"] is None


@pytest.mark.parametrize(
    "entries, status",
    [
        ([], "no_entries"),
        (history((10, 0, 40, "a")), "insufficient_history"),
        (history((10, 0, 20, "a"), (5, 70, 90, "a")), "no_previous_activity"),
    ],
)
def test_unsupported_comparisons_return_no_change(entries, status):
    result = ActivityChange(30).compare(entries)
    assert result["status"] == status
    assert result["record_count_change"] is None
    assert result["channel_share_changes"] is None


def test_window_boundaries_do_not_double_count():
    entries = [
        {"timestamp": (END - timedelta(days=age)).isoformat()} for age in (0, 30, 60)
    ]
    result = ActivityChange(30).compare(entries)
    assert result["recent_window"]["records"] == 1
    assert result["previous_window"]["records"] == 1
    assert result["entries_outside_windows"] == 1


def test_order_and_offset_styles_do_not_matter():
    entries = history((3, 0, 20, "a"), (6, 31, 59, "a"), (1, 90, 90, "a"))
    mixed = [dict(entry) for entry in reversed(entries)]
    mixed[0]["timestamp"] += "Z"
    mixed[1]["timestamp"] += "+05:00"
    assert ActivityChange(30).compare(mixed) == ActivityChange(30).compare(entries)


def test_invalid_input_is_rejected():
    with pytest.raises(ValueError):
        ActivityChange(0)
    with pytest.raises(ValueError):
        ActivityChange().compare([{"title": "no timestamp"}])


def test_result_varies_on_real_parser_output(tmp_path):
    """Guard against a metric that is constant for parsed exports."""

    def change(recent, previous):
        ages = (
            [i % 29 for i in range(recent)]
            + [31 + i % 28 for i in range(previous)]
            + [90]
        )
        cells = "".join(
            '<div class="content-cell">Watched '
            f'<a href="https://www.youtube.com/watch?v=abcdefghi{i:02d}">Video {i}</a>'
            '<br><a href="https://www.youtube.com/channel/UC1">Channel</a>'
            f"{(END - timedelta(days=age)).strftime('%b %d, %Y, %I:%M:%S %p')} UTC<br></div>"
            for i, age in enumerate(ages)
        )
        path = tmp_path / f"{recent}-{previous}.html"
        path.write_text(f"<html><body>{cells}</body></html>", encoding="utf-8")
        entries = HistoryParser(str(path), "youtube").parse().entries
        assert len(entries) == len(ages)
        return ActivityChange(30).compare(entries)["record_count_change"]

    assert change(5, 20) == pytest.approx(-0.75)
    assert change(20, 5) == pytest.approx(3.0)
