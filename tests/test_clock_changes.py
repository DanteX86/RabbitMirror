"""Order and gaps around the two yearly clock changes."""

import pytest

from rabbitmirror.activity_counts import ActivityCounts
from rabbitmirror.parsers import ParserConfig
from rabbitmirror.parsers.youtube_parser import TIMEZONE_VARIABLE, YouTubeParser
from rabbitmirror.trend_analyzer import TrendAnalyzer

# Real gaps: 40, 22 and 40 minutes. In New York the first two are 1:10 and 1:50
# AM daylight time, and the last two 1:12 and 1:52 AM standard time.
AUTUMN = [f"Nov 2, 2025, {clock}:00 AM EST" for clock in ("12:10", "12:50", "1:12")]
AUTUMN.append("Nov 2, 2025, 1:52:00 AM EST")
# Real gap: 20 minutes. New York clocks go from 1:59 to 3:00 AM.
SPRING = ["Mar 9, 2025, 1:50:00 AM EST", "Mar 9, 2025, 2:10:00 AM EST"]


@pytest.fixture(params=[None, "America/New_York"])
def zone(request, monkeypatch):
    monkeypatch.delenv(TIMEZONE_VARIABLE, raising=False)
    if request.param:
        monkeypatch.setenv(TIMEZONE_VARIABLE, request.param)
    return request.param


def records(raw_times, videos="abcd"):
    parser = YouTubeParser(ParserConfig("unused.html"))
    return [
        {"title": video, "video_id": video, **parser._timestamp_fields(raw)}
        for raw, video in zip(raw_times, videos)
    ]


@pytest.mark.parametrize(
    "raw_times, rapid_starts, sessions", [(AUTUMN, 0, 3), (SPRING, 0, 1)]
)
def test_gaps_are_the_same_with_and_without_a_zone(
    zone, raw_times, rapid_starts, sessions
):
    entries = records(raw_times)
    result = ActivityCounts().count(list(reversed(entries)))

    assert result["rapid_starts"] == rapid_starts
    assert result["sessions"] == sessions
    assert TrendAnalyzer()._count_sessions(entries) == sessions


def test_back_to_back_repeats_follow_the_real_order(zone):
    # By local time in New York, the order would be a, b, a, b.
    result = ActivityCounts().count(records(AUTUMN, videos="aabb"))

    assert result["back_to_back_repeats"] == 2


def test_hours_and_displayed_times_stay_local(monkeypatch):
    monkeypatch.setenv(TIMEZONE_VARIABLE, "America/New_York")
    result = ActivityCounts().count(records(AUTUMN))

    assert result["records_by_hour"][1] == 4
    assert result["first_record"] == "2025-11-02T01:10:00"
    assert result["last_record"] == "2025-11-02T01:52:00"


def test_local_time_is_used_for_all_records_when_one_lacks_utc(monkeypatch):
    monkeypatch.setenv(TIMEZONE_VARIABLE, "America/New_York")
    entries = records(AUTUMN)
    entries[0]["timestamp_utc"] = None
    # Local order is 1:10, 1:12, 1:50, 1:52.
    result = ActivityCounts().count(entries)

    assert result["rapid_starts"] == 2
    assert result["sessions"] == 2
    assert TrendAnalyzer()._count_sessions(entries) == 2
