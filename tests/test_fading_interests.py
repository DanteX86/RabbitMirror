import importlib.util
import json
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from click.testing import CliRunner

from rabbitmirror.cli import cli
from rabbitmirror.fading_interests import FadingInterests, render_text
from rabbitmirror.parser import HistoryParser

ROOT = Path(__file__).resolve().parents[1]
END = datetime(2026, 3, 29, 20)


def views(channel, *days_ago):
    return [
        {
            "timestamp": (END - timedelta(days=days)).isoformat(),
            "title": f"{channel} {days}",
            "channel": channel,
        }
        for days in days_ago
    ]


def background():
    """One view a day for 64 days, ending at END."""
    return views("daily", *range(64))


def finding(entries, topic, **kwargs):
    result = FadingInterests(**kwargs).compare(entries)
    return next(f for f in result["findings"] if f["topic"] == topic)


@pytest.fixture(name="demo")
def demo_fixture(tmp_path):
    spec = importlib.util.spec_from_file_location(
        "make_histories", ROOT / "examples/fading_interests/make_histories.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.write(tmp_path / "demo")


def compare_demo(demo, name):
    topics = json.loads((demo / "topics.json").read_text())
    entries = HistoryParser(str(demo / f"{name}.html"), "youtube").parse().entries
    totals = Counter(topics.get(e.get("channel")) for e in entries)
    result = FadingInterests(topics=topics).compare(entries)
    return totals, {f["topic"]: f for f in result["findings"]}, result


def test_identical_totals_with_different_timing_are_read_differently(demo):
    weekly_totals, weekly, _ = compare_demo(demo, "weekly")
    weekend_totals, weekend, _ = compare_demo(demo, "weekend")

    assert weekly_totals == weekend_totals
    assert weekly["Woodworking"]["label"] == "continuing"
    assert weekend["Woodworking"]["label"] == "burst_before"
    # Guitar goes from 12 to 0 for both viewers, so only its timing differs.
    for viewer in (weekly, weekend):
        assert viewer["Guitar"]["earlier"]["views"] == 12
        assert viewer["Guitar"]["recent"]["views"] == 0
    assert weekly["Guitar"]["label"] == "disappeared"
    assert weekend["Guitar"]["label"] == "burst_before"
    assert weekly["Guitar"]["earlier"]["views_by_week"] == [3, 3, 3, 3]
    assert weekend["Guitar"]["earlier"]["views_by_week"] == [0, 0, 12, 0]


def test_the_same_growth_is_a_new_interest_or_a_burst(demo):
    """The brief's example: 2 views, then 18, with 16 of them in one weekend."""
    _, weekly, _ = compare_demo(demo, "weekly")
    _, weekend, _ = compare_demo(demo, "weekend")

    for viewer in (weekly, weekend):
        assert viewer["Home repair"]["earlier"]["views"] == 2
        assert viewer["Home repair"]["recent"]["views"] == 18
    assert weekly["Home repair"]["label"] == "new_interest"
    assert weekend["Home repair"]["label"] == "burst_now"
    assert "with 16 of 18 in the two days from Sat 14 Mar 2026" in (
        weekend["Home repair"]["observation"]
    )


def test_every_view_is_in_a_finding_or_listed_as_unclassified(demo):
    _, findings, result = compare_demo(demo, "weekly")
    for period in ("earlier", "recent"):
        shown = sum(len(f[period]["records"]) for f in findings.values())
        start, end = result[period]["start"], result[period]["end"]
        unclassified = [
            r for r in result["unclassified"] if start < r["timestamp"] <= end
        ]
        assert shown + len(unclassified) == result[period]["views"]
    assert {r["channel"] for r in result["unclassified"]} == {"Curious Clips", None}


def test_faded_needs_both_count_and_share_to_drop():
    before = (29, 32, 36, 39, 43, 46, 50, 53)
    faded = background() + views("a", *before, 5, 12)
    assert finding(faded, "a")["label"] == "faded"

    # Everything drops together: the count halves but the share holds.
    quiet = views("daily", 0, 7, 14, 21, *range(28, 56), 60) + views("a", *before, 5)
    assert finding(quiet, "a")["label"] == "continuing"

    # The count holds while other viewing grows: only the share falls.
    crowded = background() + views("a", *before, 1, 4, 8, 11, 15, 18, 22, 25)
    crowded += views("b", *(day / 4 for day in range(1, 110)))
    result = finding(crowded, "a")
    assert result["recent"]["share"] < result["earlier"]["share"] / 2
    assert result["label"] == "continuing"


def test_small_or_irregular_topics_are_not_called_faded():
    entries = background() + views("rare", 30, 45) + views("two-week", 29, 32, 36, 39)
    assert finding(entries, "rare")["label"] == "too_few_views"
    assert finding(entries, "two-week")["label"] == "not_regular_before"
    fresh = background() + views("fresh", 1, 2, 3, 4)
    assert finding(fresh, "fresh")["label"] == "growing"


HABIT = (29, 33, 36, 40, 43, 47, 50, 54)  # two views in each earlier week


def binge(day, count):
    """``count`` views within a few hours."""
    return [day + i / 100 for i in range(count)]


def test_a_binge_does_not_hide_the_habit_around_it():
    stopped = finding(background() + views("a", *HABIT, *binge(45, 24)), "a")
    assert stopped["label"] == "disappeared"
    assert "Without those two days, 8 views still fell in 4 of 4 weeks" in (
        stopped["observation"]
    )

    # The habit is unchanged, so the end of the binge is not a fading interest.
    recent = [day - 28 for day in HABIT]
    steady = background() + views("a", *HABIT, *binge(45, 24), *recent)
    assert finding(steady, "a")["label"] == "continuing"

    # A recent binge does not hide a habit that carries on either.
    busy = background() + views("a", *HABIT, *recent, *binge(17, 24))
    assert finding(busy, "a")["label"] == "continuing"


def test_a_binge_with_a_few_stray_views_is_still_a_burst():
    strays = background() + views("a", *binge(45, 16), 30, 54)
    assert finding(strays, "a")["label"] == "burst_before"


@pytest.mark.parametrize(
    "recent", [binge(10, 8), (27, 26, 25, 24, 23), (27, 26, 20, 19, 18)]
)
def test_regular_viewing_that_becomes_bunched_is_not_called_continuing(recent):
    result = finding(background() + views("a", *HABIT, *recent), "a")
    assert result["label"] == "uneven_now"
    assert "may be fading" in result["interpretation"]


NOW = tuple(day - 28 for day in HABIT)  # two views in each recent week


@pytest.mark.parametrize(
    "days, label",
    [
        (NOW, "new_interest"),
        ((*NOW, 60), "new_interest"),  # one old view is not an old interest
        ((*NOW, 57, 58, 60, 62), "returned"),
        ((*NOW, *binge(45, 16)), "new_interest"),  # an earlier binge was no habit
        ((*NOW, *binge(17, 24)), "new_interest"),  # nor does a recent one hide it
        (binge(10, 8), "burst_now"),
        ((*binge(10, 8), 57, 58, 60, 62), "burst_now"),
        ((1, 2, 3, 4, 5, 6), "growing"),
        ((*NOW, 30, 33, 36, 39, 40), "not_regular_before"),  # 5 to 8: not doubled
        ((*HABIT, *NOW, *binge(10, 30)), "continuing"),  # regular all along
        ((1, 8, 15), "too_few_views"),
    ],
)
def test_recent_growth(days, label):
    assert finding(background() + views("a", *days), "a")["label"] == label


def test_growth_needs_both_count_and_share_to_rise():
    # Everything grows together: the count doubles but the share holds.
    quiet = views("daily", *range(28), 28, 35, 42, 49, 56, 60)
    quiet += views("a", *NOW, 30, 33)
    result = finding(quiet, "a")
    assert result["recent"]["views"] == 4 * result["earlier"]["views"]
    assert result["label"] == "not_regular_before"


@pytest.mark.parametrize("days", [binge(10, 8), (1, 2, 3, 4, 5, 6)])
def test_recent_growth_in_an_old_interest_is_not_called_new(days):
    old = finding(background() + views("a", *days, 57, 58, 60, 62), "a")
    assert "so it is not new" in old["interpretation"]
    fresh = finding(background() + views("a", *days), "a")
    assert "not new" not in fresh["interpretation"]


def test_topics_with_too_few_views_are_summarized():
    entries = background() + views("once", 3) + views("twice", 5, 40)
    result = FadingInterests().compare(entries)
    text = render_text(result)
    assert "Too few views to interpret: 2 topics with 3 views in all" in text
    assert "TOO FEW VIEWS: once" not in text
    assert "TOO FEW VIEWS: once" in render_text(result, show_records=True)


def test_older_views_are_counted_in_the_observation():
    result = finding(background() + views("a", *NOW, 57, 58, 60, 62), "a")
    assert result["older_views"] == 4
    assert "Older views, from before both periods: 4." in result["observation"]


@pytest.mark.parametrize(
    "entries, status",
    [
        ([], "no_entries"),
        (views("a", *range(40)), "insufficient_history"),
        (views("a", 0, 1, 70), "no_earlier_activity"),
    ],
)
def test_unsupported_histories_give_a_reason_and_no_findings(entries, status):
    result = FadingInterests().compare(entries)
    assert result["status"] == status
    assert result["findings"] == []
    assert "compared" in render_text(result) or status == "no_entries"


def test_thin_gapped_and_unusable_data_are_flagged():
    entries = views("a", 0, 1, 2, 20, 30, 37, 44, 51, 60)
    result = FadingInterests().compare(entries, unusable_records=3)
    cautions = " ".join(result["cautions"])
    assert "3 records in the export" in cautions
    assert "earlier period has only 4 views" in cautions
    assert "recent period has no records at all" in cautions
    assert all(f["tentative"] for f in result["findings"])
    assert FadingInterests().compare(background())["cautions"] == []


def test_period_boundaries_count_each_view_once():
    result = finding(views("a", 0, 28, 35, 42, 49, 56, 60), "a")
    assert result["recent"]["views_by_week"] == [0, 0, 0, 1]
    assert result["earlier"]["views_by_week"] == [1, 1, 1, 1]


def test_weeks_must_allow_regularity():
    with pytest.raises(ValueError):
        FadingInterests(weeks=1)


def test_command_shows_records_and_saves_the_result(demo, tmp_path):
    output = tmp_path / "result.json"
    arguments = ["analyze", "fading-interests", str(demo / "weekly.html")]
    topics = ["--topics", str(demo / "topics.json")]
    run = CliRunner().invoke(cli, [*arguments, *topics, "--records", "-o", str(output)])
    assert run.exit_code == 0, run.output
    assert "DISAPPEARED: Guitar" in run.output
    assert "Six String Basics #1 " in run.output
    assert "the cause of any change stays open" in run.output
    saved = json.loads(output.read_text())
    assert saved["findings"][0]["topic"] == "Guitar"
    assert saved["rules"]["change_ratio"] == 0.5

    by_channel = CliRunner().invoke(cli, arguments)
    assert "each channel is treated as its own topic" in by_channel.output

    bad = tmp_path / "bad.json"
    bad.write_text('["not a mapping"]')
    refused = CliRunner().invoke(cli, [*arguments, "--topics", str(bad)])
    assert refused.exit_code == 1
    assert "JSON object" in refused.output
