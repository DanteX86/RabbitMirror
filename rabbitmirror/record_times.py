"""Times for ordering records and measuring the gaps between them."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


def utc_times(entries: List[Dict[str, Any]]) -> Optional[List[datetime]]:
    """Return each entry's UTC time, or ``None`` if any entry lacks one.

    Local clocks repeat an hour in autumn and skip one in spring, so local times
    can give the wrong order and gaps. UTC and local times must not be mixed in
    one sort, so callers use local time for every entry when this is ``None``.
    """
    times = []
    for entry in entries:
        value = entry.get("timestamp_utc")
        if not value:
            return None
        when = datetime.fromisoformat(value)
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        times.append(when.astimezone(timezone.utc))
    return times
