"""Show what has faded, what is new, and the records behind each finding.

Compares two adjacent, equal-length periods ending at the last dated record.
Unlike a before/after count, it asks whether a topic was a *regular* part of the
earlier period and is one now, so one busy weekend is mistaken for neither a lost
interest nor a new one.
"""

import math
from collections import Counter
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Mapping, Optional, Tuple

from .activity_change import ActivityChange

INTERPRETATION = (
    "RabbitMirror's reading of recorded viewing, not YouTube's profile of you. "
    "A watch history does not record what YouTube offered, so the cause of any "
    "change stays open."
)

# Draft judgement calls, returned with every result so a reader can question them.
RULES = {
    "regular_week_share": 0.75,  # watched in at least this share of earlier weeks
    "burst_share": 0.75,  # at least this share of views within two calendar days
    "change_ratio": 0.5,  # count and share both at or below this ratio of the other
    "min_topic_views": 4,  # fewer views than this are not interpreted
    "min_period_views": 20,  # fewer views than this make a period thin
    "gap_days": 7,  # flag this many days in a row without any record
}

Dated = List[Tuple[datetime, Dict[str, Any]]]


class FadingInterests:
    """Compare what was regular in the earlier period with the recent one."""

    def __init__(self, weeks: int = 4, topics: Optional[Mapping[str, str]] = None):
        """``topics`` maps channel names to topics; without it, channels are used."""
        if weeks < 2:
            raise ValueError("weeks must be at least 2 to tell regular from one-off")
        self.weeks = weeks
        self.topics = topics

    def compare(
        self, entries: List[Dict[str, Any]], unusable_records: int = 0
    ) -> Dict[str, Any]:
        """Return findings, or a status explaining why there are none.

        ``unusable_records`` is the number of export records the parser left out.
        """
        result: Dict[str, Any] = {
            "status": "no_entries",
            "interpretation": INTERPRETATION,
            "topic_source": "channel" if self.topics is None else "topic_file",
            "rules": dict(RULES),
            "weeks_per_period": self.weeks,
            "earlier": None,
            "recent": None,
            "cautions": [],
            "findings": [],
            "unclassified": [],
        }
        if unusable_records:
            result["cautions"].append(
                f"{unusable_records} records in the export have no usable date or "
                "link. They are left out and could belong to either period."
            )
        if not entries:
            return result

        dated = sorted(
            ((ActivityChange._wall_time(entry), entry) for entry in entries),
            key=lambda item: item[0],
        )
        length = timedelta(weeks=self.weeks)
        end = dated[-1][0]
        middle, start = end - length, end - 2 * length
        earlier = [item for item in dated if start < item[0] <= middle]
        recent = [item for item in dated if middle < item[0]]
        result["earlier"] = {
            "start": start.isoformat(),
            "end": middle.isoformat(),
            "views": len(earlier),
        }
        result["recent"] = {
            "start": middle.isoformat(),
            "end": end.isoformat(),
            "views": len(recent),
        }

        if dated[0][0] > start:
            result["status"] = "insufficient_history"
            return result
        if not earlier:
            result["status"] = "no_earlier_activity"
            return result

        result["status"] = "compared"
        result["cautions"] += self._cautions("earlier", earlier, start, middle)
        result["cautions"] += self._cautions("recent", recent, middle, end)
        thin = min(len(earlier), len(recent)) < RULES["min_period_views"]

        older: Counter = Counter(
            self._topic(entry) for when, entry in dated if when <= start
        )
        groups: Dict[str, Tuple[Dated, Dated]] = {}
        for index, period in enumerate((earlier, recent)):
            for when, entry in period:
                topic = self._topic(entry)
                if topic is None:
                    result["unclassified"].append(self._record(when, entry))
                else:
                    groups.setdefault(topic, ([], []))[index].append((when, entry))

        for topic, (before, after) in groups.items():
            result["findings"].append(
                self._finding(
                    topic,
                    self._pattern(before, len(earlier), start),
                    self._pattern(after, len(recent), middle),
                    older[topic],
                    thin,
                )
            )
        order = list(TEXT)
        result["findings"].sort(
            key=lambda f: (order.index(f["label"]), -f["earlier"]["views"], f["topic"])
        )
        return result

    def _topic(self, entry: Dict[str, Any]) -> Optional[str]:
        channel = entry.get("channel")
        if not channel:
            return None
        return channel if self.topics is None else self.topics.get(channel)

    @staticmethod
    def _record(when: datetime, entry: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "timestamp": when.isoformat(),
            "title": entry.get("title"),
            "channel": entry.get("channel"),
            "url": entry.get("url"),
        }

    @staticmethod
    def _cautions(
        name: str, period: Dated, start: datetime, end: datetime
    ) -> List[str]:
        cautions = []
        if len(period) < RULES["min_period_views"]:
            cautions.append(
                f"The {name} period has only {len(period)} views, so shares can "
                "swing on a few videos."
            )
        times = [start, *(when for when, _ in period), end]
        gap_start, gap_end = max(
            zip(times, times[1:]), key=lambda pair: pair[1] - pair[0]
        )
        if gap_end - gap_start >= timedelta(days=RULES["gap_days"]):
            cautions.append(
                f"The {name} period has no records at all from {_day(gap_start)} to "
                f"{_day(gap_end)}. History may have been paused or deleted, or "
                "nothing was watched."
            )
        return cautions

    def _pattern(self, views: Dated, total: int, start: datetime) -> Dict[str, Any]:
        """Describe how one topic's views were spread through one period."""
        by_week = [0] * self.weeks
        by_day: Counter = Counter()
        for when, _ in views:
            by_week[self._week(when, start)] += 1
            by_day[when.date()] += 1
        busiest, busiest_views = None, 0
        for day in sorted(by_day):
            count = by_day[day] + by_day.get(day + timedelta(days=1), 0)
            if count > busiest_views:
                busiest, busiest_views = day, count
        return {
            "views": len(views),
            "share": len(views) / total,
            "period_views": total,
            "views_by_week": by_week,
            "active_weeks": sum(1 for count in by_week if count),
            "busiest_two_days_from": busiest.isoformat() if busiest else None,
            "busiest_two_days_views": busiest_views,
            "outside_busiest": self._outside_busiest(
                views, total, start, busiest, busiest_views
            ),
            "records": [self._record(when, entry) for when, entry in views],
        }

    def _week(self, when: datetime, start: datetime) -> int:
        # Periods exclude their start, so a view exactly a week in is week one.
        return math.ceil((when - start) / timedelta(weeks=1)) - 1

    def _outside_busiest(
        self,
        views: Dated,
        total: int,
        start: datetime,
        busiest: Optional[date],
        busiest_views: int,
    ) -> Optional[Dict[str, Any]]:
        """Describe the views around a burst, or None if there was no burst."""
        if busiest is None or busiest_views < RULES["burst_share"] * len(views):
            return None
        burst = (busiest, busiest + timedelta(days=1))
        weeks = [
            self._week(when, start) for when, _ in views if when.date() not in burst
        ]
        return {
            "views": len(weeks),
            "share": len(weeks) / (total - busiest_views) if weeks else 0.0,
            "active_weeks": len(set(weeks)),
        }

    def _is_regular(self, pattern: Dict[str, Any]) -> bool:
        return (
            pattern["views"] >= RULES["min_topic_views"]
            and pattern["active_weeks"] >= RULES["regular_week_share"] * self.weeks
        )

    def _habit(self, period: Dict[str, Any]) -> Dict[str, Any]:
        """Return the views to judge a habit by, leaving out a burst on top of one."""
        outside = period["outside_busiest"]
        return outside if outside and self._is_regular(outside) else period

    def _finding(
        self,
        topic: str,
        before: Dict[str, Any],
        after: Dict[str, Any],
        older: int,
        thin: bool,
    ) -> Dict[str, Any]:
        label = self._label(before, after, older)
        interpretation, alternative = TEXT[label]
        if label in ("burst_now", "growing") and older >= RULES["min_topic_views"]:
            interpretation += " You also watched it further back, so it is not new."
        return {
            "topic": topic,
            "label": label,
            "tentative": thin or label == "too_few_views",
            "observation": self._observation(before, after, older),
            "interpretation": interpretation,
            "alternative": alternative,
            "older_views": older,
            "earlier": before,
            "recent": after,
        }

    def _label(self, before: Dict[str, Any], after: Dict[str, Any], older: int) -> str:
        if max(before["views"], after["views"]) < RULES["min_topic_views"]:
            return "too_few_views"
        habit, now = self._habit(before), self._habit(after)
        burst_before = before["outside_busiest"] and habit is before
        burst_now = after["outside_busiest"] and now is after
        regular_now = self._is_regular(now) and not burst_now
        if burst_before or not self._is_regular(habit):
            # An earlier burst was not a habit, so it does not hide a new one.
            usual = before["outside_busiest"] if burst_before else before
            if regular_now and self._at_most_half(usual, now):
                returned = older >= RULES["min_topic_views"]
                return "returned" if returned else "new_interest"
            if after["views"] >= RULES["min_topic_views"] and self._at_most_half(
                before, after
            ):
                return "burst_now" if burst_now else "growing"
            return "burst_before" if burst_before else "not_regular_before"
        if not after["views"]:
            return "disappeared"
        if self._at_most_half(now, habit):
            return "faded"
        # Too few recent views cannot show whether viewing is still regular.
        if after["views"] >= RULES["min_topic_views"] and not regular_now:
            return "uneven_now"
        return "continuing"

    @staticmethod
    def _at_most_half(less: Dict[str, Any], more: Dict[str, Any]) -> bool:
        ratio = RULES["change_ratio"]
        return bool(
            less["views"] <= ratio * more["views"]
            and less["share"] <= ratio * more["share"]
        )

    def _observation(
        self, before: Dict[str, Any], after: Dict[str, Any], older: int
    ) -> str:
        text = (
            f"{before['views']} of {before['period_views']} views "
            f"({before['share']:.0%}) earlier, {after['views']} of "
            f"{after['period_views']} ({after['share']:.0%}) recently."
        )
        for name, period in (("Earlier", before), ("Recent", after)):
            if period["views"]:
                text += (
                    f" {name} views fell in {period['active_weeks']} of "
                    f"{self.weeks} weeks"
                )
                held = period["busiest_two_days_views"]
                if held >= period["views"] / 2 and period["views"] > 2:
                    first = datetime.fromisoformat(period["busiest_two_days_from"])
                    text += (
                        f", with {held} of {period['views']} in the two days "
                        f"from {_day(first)}"
                    )
                text += "."
                habit = self._habit(period)
                if habit is not period:
                    text += (
                        f" Without those two days, {habit['views']} views still fell "
                        f"in {habit['active_weeks']} of {self.weeks} weeks."
                    )
        if older:
            text += f" Older views, from before both periods: {older}."
        return text


# Label -> (interpretation, plausible alternative), in display order.
TEXT = {
    "disappeared": (
        "This was a regular part of your viewing and has no recent records.",
        "You may have finished with it, moved to another app or account, or found "
        "it on channels not grouped here.",
    ),
    "faded": (
        "This was a regular part of your viewing and now takes up much less of it.",
        "A busy month, a season ending or a channel posting less would look the same.",
    ),
    "uneven_now": (
        "This was a regular part of your viewing, but your recent views are bunched "
        "together. It may be fading.",
        "You may be watching the same amount on fewer days, or have been away for "
        "part of the period.",
    ),
    "new_interest": (
        "This was not a regular part of your viewing before, and now it is. It is too "
        "early to call it lasting.",
        "It could be a project that ends in a few weeks, or something watched for "
        "someone else.",
    ),
    "returned": (
        "You watched this further back, not regularly in the earlier period, and "
        "regularly now.",
        "It may come and go with a season or a channel's schedule.",
    ),
    "burst_now": (
        "This takes up more of your recent viewing, but most of it came within two "
        "days. That is too little to call it a habit.",
        "It could be a one-off project, or the start of something that lasts.",
    ),
    "growing": (
        "This takes up more of your recent viewing, but not across enough weeks to "
        "call it regular.",
        "It may be an interest that only just started, or a passing one.",
    ),
    "burst_before": (
        "Most earlier views came within two days, so this looks like a short burst "
        "rather than an established habit.",
        "It could be a lasting interest you happened to catch up on in one sitting.",
    ),
    "not_regular_before": (
        "You watched this earlier, but not often enough to call it regular.",
        "Some interests are regular but slow, such as a monthly series. A longer "
        "period could show that.",
    ),
    "continuing": (
        "This was regular before and has not clearly faded.",
        "The topic may hold steady while the videos inside it change.",
    ),
    "too_few_views": (
        "There are too few views to interpret.",
        "Any pattern here could be chance.",
    ),
}

STATUS_TEXT = {
    "no_entries": "No dated records to compare.",
    "insufficient_history": (
        "The history does not reach back far enough to cover the earlier period, "
        "so nothing is compared. Try fewer weeks."
    ),
    "no_earlier_activity": "The earlier period has no records, so nothing is compared.",
}

HEADINGS = {
    "disappeared": "DISAPPEARED",
    "faded": "FADED",
    "uneven_now": "REGULAR BEFORE, UNEVEN NOW",
    "new_interest": "NEW INTEREST",
    "returned": "RETURNED",
    "burst_now": "RECENT BURST",
    "growing": "MORE THAN BEFORE, NOT REGULAR",
    "burst_before": "SHORT BURST EARLIER",
    "not_regular_before": "NOT REGULAR EARLIER",
    "continuing": "CONTINUING",
    "too_few_views": "TOO FEW VIEWS",
}


def _day(when: datetime) -> str:
    return f"{when:%a} {when.day} {when:%b %Y}"


def _record_line(record: Dict[str, Any]) -> str:
    when = datetime.fromisoformat(record["timestamp"])
    channel = record["channel"] or "no channel recorded"
    return f"    {_day(when)} {when:%H:%M}  {record['title']} ({channel})"


def render_text(result: Dict[str, Any], show_records: bool = False) -> str:
    """Render a comparison for reading in a terminal."""
    lines = ["What has faded in your viewing, and what is new?", ""]
    for name in ("earlier", "recent"):
        period = result[name]
        if period:
            dates = [_day(datetime.fromisoformat(period[k])) for k in ("start", "end")]
            lines.append(
                f"{name.capitalize():8} {dates[0]} to {dates[1]}: {period['views']} views"
            )
    lines += [f"Caution: {caution}" for caution in result["cautions"]]
    if result["status"] != "compared":
        return "\n".join([*lines, STATUS_TEXT[result["status"]]])

    if result["topic_source"] == "channel":
        lines.append(
            "Topics: none supplied, so each channel is treated as its own topic."
        )
    else:
        lines.append("Topics: assigned by channel, from the topic file you supplied.")
    lines.append(
        f"Unclassified: {len(result['unclassified'])} views. They count towards "
        "each period's total."
    )
    if show_records:
        lines += [_record_line(record) for record in result["unclassified"]]

    few = [f for f in result["findings"] if f["label"] == "too_few_views"]
    if few and not show_records:
        count = sum(f["earlier"]["views"] + f["recent"]["views"] for f in few)
        lines.append(
            f"Too few views to interpret: {len(few)} topics with {count} views in all. "
            "Use --records to list them."
        )
    for finding in result["findings"]:
        if finding["label"] == "too_few_views" and not show_records:
            continue
        tentative = " (tentative)" if finding["tentative"] else ""
        weeks = " | ".join(
            " ".join(str(n) for n in finding[name]["views_by_week"])
            for name in ("earlier", "recent")
        )
        lines += [
            "",
            f"{HEADINGS[finding['label']]}: {finding['topic']}{tentative}",
            f"  Views per week, earlier | recent:  {weeks}",
            f"  Observed:  {finding['observation']}",
            f"  Reading:   {finding['interpretation']}",
            f"  Or maybe:  {finding['alternative']}",
        ]
        if show_records:
            for name in ("earlier", "recent"):
                lines.append(f"  {name.capitalize()} records:")
                records = finding[name]["records"]
                lines += [_record_line(r) for r in records] or ["    none"]
    return "\n".join([*lines, "", result["interpretation"]])
