"""Count repeats, rapid starts, sessions and viewing times in a watch history."""

from collections import Counter
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

INTERPRETATION = (
    "Counts of recorded viewing only. People replaying music, watching short "
    "videos or following a series can produce any of these counts, so they are "
    "not evidence of automation or manipulation."
)
MOST_REPEATED_LIMIT = 10


class ActivityCounts:
    """Count simple features of recorded viewing.

    Counts are descriptive. They are deliberately not combined into a score or
    given a confidence value, because nothing here has been validated against
    known cases.
    """

    def __init__(self, rapid_minutes: float = 5, session_gap_minutes: float = 30):
        if rapid_minutes <= 0:
            raise ValueError("rapid_minutes must be greater than 0")
        if session_gap_minutes <= 0:
            raise ValueError("session_gap_minutes must be greater than 0")
        self.rapid_minutes = rapid_minutes
        self.session_gap_minutes = session_gap_minutes

    def count(self, entries: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Return the counts for a list of parsed entries.

        Two records are the same video when their ``video_id`` matches or, when a
        record has no ``video_id``, when its title matches exactly. Records with
        neither are left out of the repeat counts.
        """
        dated = sorted(
            ((self._wall_time(entry), entry) for entry in entries),
            key=lambda pair: pair[0],
        )
        times = [when for when, _ in dated]
        videos = [self._video(entry) for _, entry in dated]
        gaps = [later - earlier for earlier, later in zip(times, times[1:])]
        views = Counter(video for video in videos if video is not None)
        titles = {
            video: entry.get("title")
            for video, (_, entry) in zip(videos, dated)
            if video is not None
        }
        channels = {entry["channel"] for entry in entries if entry.get("channel")}
        sessions = self._session_sizes(gaps) if times else []
        hours = Counter(when.hour for when in times)
        weekdays = Counter(when.weekday() for when in times)

        return {
            "interpretation": INTERPRETATION,
            "settings": {
                "rapid_minutes": self.rapid_minutes,
                "session_gap_minutes": self.session_gap_minutes,
            },
            "records": len(entries),
            "first_record": times[0].isoformat() if times else None,
            "last_record": times[-1].isoformat() if times else None,
            "unique_channels": len(channels),
            "records_without_channel": sum(
                1 for entry in entries if not entry.get("channel")
            ),
            "unique_videos": len(views),
            "records_without_video": videos.count(None),
            "repeat_views": sum(views.values()) - len(views),
            "back_to_back_repeats": sum(
                1
                for before, after in zip(videos, videos[1:])
                if before is not None and before == after
            ),
            "most_repeated_videos": [
                {"title": titles[video], "views": count}
                for video, count in views.most_common(MOST_REPEATED_LIMIT)
                if count > 1
            ],
            "rapid_starts": sum(
                1 for gap in gaps if gap < timedelta(minutes=self.rapid_minutes)
            ),
            "sessions": len(sessions),
            "largest_session_records": max(sessions, default=0),
            "records_by_hour": [hours[hour] for hour in range(24)],
            "records_by_weekday": [weekdays[day] for day in range(7)],
        }

    def _session_sizes(self, gaps: List[timedelta]) -> List[int]:
        """Split at gaps longer than the session gap and return records per session."""
        sizes = [1]
        for gap in gaps:
            if gap > timedelta(minutes=self.session_gap_minutes):
                sizes.append(1)
            else:
                sizes[-1] += 1
        return sizes

    @staticmethod
    def _video(entry: Dict[str, Any]) -> Optional[str]:
        if entry.get("video_id"):
            return f"id:{entry['video_id']}"
        if entry.get("title"):
            return f"title:{entry['title']}"
        return None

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
