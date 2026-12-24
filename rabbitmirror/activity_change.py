"""Compare recorded viewing activity in two adjacent, equal-length periods."""

from collections import Counter
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

INTERPRETATION = (
    "Describes changes in recorded viewing only. A watch history does not record "
    "what was recommended or withheld, so these figures cannot show suppression "
    "or explain why viewing changed."
)


class ActivityChange:
    """Describe how recorded viewing changed between two adjacent periods.

    The recent window is the ``period_days`` ending at the last record; the
    previous window is the ``period_days`` before it. Both exclude their start
    and include their end. Because the recent window is anchored to the last
    record, it always contains at least one record.
    """

    def __init__(self, period_days: int = 30):
        if period_days < 1:
            raise ValueError("period_days must be at least 1")
        self.period_days = period_days

    def compare(self, entries: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Compare the two periods.

        Change fields are ``None`` when the history cannot support them; see
        ``status``.
        """
        if not entries:
            return self._result("no_entries")

        dated = [(self._wall_time(entry), entry) for entry in entries]
        first = min(when for when, _ in dated)
        end = max(when for when, _ in dated)
        middle = end - timedelta(days=self.period_days)
        start = middle - timedelta(days=self.period_days)

        previous = [entry for when, entry in dated if start < when <= middle]
        recent = [entry for when, entry in dated if middle < when <= end]
        windows = {
            "previous_window": self._window(start, middle, previous),
            "recent_window": self._window(middle, end, recent),
            "entries_outside_windows": len(entries) - len(previous) - len(recent),
        }

        if first > start:
            return self._result("insufficient_history", **windows)
        if not previous:
            return self._result("no_previous_activity", **windows)
        return self._result(
            "compared",
            **windows,
            record_count_change=len(recent) / len(previous) - 1.0,
            channel_share_changes=self._channel_share_changes(previous, recent),
        )

    def _result(self, status: str, **values: Any) -> Dict[str, Any]:
        result: Dict[str, Any] = {
            "status": status,
            "interpretation": INTERPRETATION,
            "period_days": self.period_days,
            "previous_window": None,
            "recent_window": None,
            "entries_outside_windows": 0,
            "record_count_change": None,
            "channel_share_changes": None,
        }
        result.update(values)
        return result

    @staticmethod
    def _wall_time(entry: Dict[str, Any]) -> datetime:
        """Read the parser's local wall time, ignoring any UTC offset."""
        value = entry.get("timestamp")
        if not isinstance(value, str):
            raise ValueError("Every entry needs an ISO timestamp")
        # Python 3.9 and 3.10 do not accept a trailing "Z".
        if value.endswith("Z"):
            value = value[:-1]
        return datetime.fromisoformat(value).replace(tzinfo=None)

    @staticmethod
    def _window(
        start: datetime, end: datetime, entries: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        channels = [entry["channel"] for entry in entries if entry.get("channel")]
        return {
            "start": start.isoformat(),
            "end": end.isoformat(),
            "records": len(entries),
            "records_without_channel": len(entries) - len(channels),
            "unique_channels": len(set(channels)),
        }

    @staticmethod
    def _channel_share_changes(
        previous: List[Dict[str, Any]], recent: List[Dict[str, Any]]
    ) -> Optional[List[Dict[str, Any]]]:
        """List each channel's share of channel-labelled records, largest move first."""
        before = Counter(e["channel"] for e in previous if e.get("channel"))
        after = Counter(e["channel"] for e in recent if e.get("channel"))
        if not before or not after:
            return None
        before_total, after_total = sum(before.values()), sum(after.values())
        changes = []
        for channel in before.keys() | after.keys():
            previous_share = before[channel] / before_total
            recent_share = after[channel] / after_total
            changes.append(
                {
                    "channel": channel,
                    "previous_share": previous_share,
                    "recent_share": recent_share,
                    "change": recent_share - previous_share,
                }
            )
        return sorted(changes, key=lambda c: (-abs(c["change"]), c["channel"]))
