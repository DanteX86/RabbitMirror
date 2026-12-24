"""Write two fictional Takeout-style histories with identical topic totals.

Both viewers watch the same videos on the same channels. Only the dates of the
Woodworking, Guitar and Home repair videos differ: one viewer spreads them over
weeks, the other watches each set in a single weekend.

Usage: python examples/fading_interests/make_histories.py [OUTPUT_DIR]
"""

import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

END = datetime(2026, 3, 29, 20)  # a Sunday; also the last record of both histories
TOPICS = {
    "Oak Street Workshop": "Woodworking",
    "Six String Basics": "Guitar",
    "Fix It Yourself": "Home repair",
    "Evening Headlines": "News",
    "Weeknight Kitchen": "Cooking",
}


def _shared():
    """Records that are the same for both viewers."""
    views = [("Evening Headlines", END - timedelta(days=d)) for d in range(64)]
    for week in range(8):
        for days in (1, 4):
            when = END - timedelta(weeks=week, days=days, hours=1)
            views.append(("Weeknight Kitchen", when))
    # Two early Home repair views and two recent ones, before the rest are added.
    for days in (5, 25, 38, 47):
        views.append(("Fix It Yourself", END - timedelta(days=days, hours=5)))
    # One channel missing from the topic file and one record without a channel.
    views.append(("Curious Clips", END - timedelta(days=10, hours=2)))
    views.append((None, END - timedelta(days=40, hours=2)))
    return views


def _weekend(saturday, count):
    """Spread a set of views over one Saturday and Sunday."""
    half = count // 2
    return [
        saturday + timedelta(days=i // half, hours=10 + i % half) for i in range(count)
    ]


def weekly_viewer():
    """Woodworking throughout; Guitar, then none; Home repair in recent weeks."""
    wood = [
        END - timedelta(weeks=week, days=days, hours=3)
        for week in range(8)
        for days in (2, 5)
    ]
    guitar = [
        END - timedelta(weeks=week, days=days, hours=4)
        for week in range(4, 8)
        for days in (1, 3, 6)
    ]
    repair = [
        END - timedelta(weeks=week, days=days, hours=5)
        for week in range(4)
        for days in (1, 2, 3, 6)
    ]
    return wood, guitar, repair


def weekend_viewer():
    """The same numbers of videos, each set in one weekend."""
    return (
        _weekend(datetime(2026, 2, 7), 16),
        _weekend(datetime(2026, 2, 21), 12),
        _weekend(datetime(2026, 3, 14), 16),
    )


def _html(wood, guitar, repair):
    views = _shared()
    views += [("Oak Street Workshop", when) for when in wood]
    views += [("Six String Basics", when) for when in guitar]
    views += [("Fix It Yourself", when) for when in repair]
    views.sort(key=lambda view: view[1])
    seen: dict = {}
    cells = []
    for channel, when in views:
        name = channel or "Unlisted clip"
        seen[name] = seen.get(name, 0) + 1
        number = seen[name]
        video = f"{''.join(name.split())[:8]}{number:03d}"
        link = (
            f'<a href="https://www.youtube.com/channel/UCfictional">{channel}</a><br>'
            if channel
            else ""
        )
        cells.append(
            '<div class="content-cell mdl-cell mdl-cell--6-col">Watched '
            f'<a href="https://www.youtube.com/watch?v={video}">{name} #{number}</a>'
            f"<br>{link}{when.strftime('%b %d, %Y, %I:%M:%S %p')} UTC<br></div>"
        )
    body = "\n".join(reversed(cells))  # Takeout lists the newest record first
    return (
        '<!doctype html><html><head><meta charset="utf-8">'
        "<title>Fictional Watch History</title></head><body>\n"
        f"{body}\n</body></html>\n"
    )


def write(output_dir):
    """Write both histories and the topic file, and return the directory."""
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    (output / "weekly.html").write_text(_html(*weekly_viewer()), encoding="utf-8")
    (output / "weekend.html").write_text(_html(*weekend_viewer()), encoding="utf-8")
    (output / "topics.json").write_text(json.dumps(TOPICS, indent=2), encoding="utf-8")
    return output


if __name__ == "__main__":
    print(write(sys.argv[1] if len(sys.argv) > 1 else "fading_interests_demo"))
