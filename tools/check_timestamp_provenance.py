#!/usr/bin/env python3
"""Reproduce the synthetic timestamp baseline without using personal history.

Run from an installed RabbitMirror checkout:
    python tools/check_timestamp_provenance.py --output timestamp-provenance.json

For historical comparison, use --source-root to select a separate source tree.
That directory must be a trusted local checkout: this script imports its code.
"""

import argparse
import hashlib
import json
import platform
import sys
from datetime import datetime
from pathlib import Path
from unittest.mock import patch


def main():
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, default=root)
    parser.add_argument(
        "--fixture",
        type=Path,
        default=root / "tests/fixtures/timestamp_provenance.html",
    )
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    source_root = args.source_root.resolve()
    fixture = args.fixture.resolve()
    sys.path.insert(0, str(source_root))

    from rabbitmirror.parser import HistoryParser

    snapshots = []
    clocks = (datetime(2026, 1, 1, 10), datetime(2026, 1, 2, 11))
    for clock in clocks:

        class FrozenDateTime(datetime):
            @classmethod
            def now(cls, tz=None):
                return clock if tz is None else clock.astimezone(tz)

        with patch("rabbitmirror.parsers.youtube_parser.datetime", FrozenDateTime):
            with patch("rabbitmirror.parsers.base_parser.datetime", FrozenDateTime):
                result = HistoryParser(str(fixture)).parse()
        snapshots.append(
            {
                "processing_clock": clock.isoformat(),
                "parser_version": result.parser_version,
                "entries": result.entries,
                "excluded_entries": getattr(result, "excluded_entries", []),
                "date_range": result.date_range,
                "counts": {
                    "total": result.total_entries,
                    "successful": result.successful_entries,
                    "failed": result.failed_entries,
                },
                "warnings": result.warnings,
            }
        )

    first, second = snapshots
    changed_titles = [
        before["title"]
        for before, after in zip(first["entries"], second["entries"])
        if before.get("timestamp") != after.get("timestamp")
    ]
    comparisons = {
        "entries_identical": first["entries"] == second["entries"],
        "exclusions_identical": first["excluded_entries"] == second["excluded_entries"],
        "date_range_identical": first["date_range"] == second["date_range"],
        "changed_event_times": changed_titles,
    }
    source_files = (
        "rabbitmirror/parser.py",
        "rabbitmirror/parsers/base_parser.py",
        "rabbitmirror/parsers/youtube_parser.py",
    )
    evidence = {
        "scope": "synthetic HTML timestamp reproducibility; not a model benchmark",
        "python": platform.python_version(),
        "harness_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "fixture_sha256": hashlib.sha256(fixture.read_bytes()).hexdigest(),
        "source_sha256": {
            name: hashlib.sha256((source_root / name).read_bytes()).hexdigest()
            for name in source_files
        },
        "comparison": comparisons,
        "runs": snapshots,
    }
    content = json.dumps(evidence, indent=2, ensure_ascii=False) + "\n"
    if args.output:
        args.output.write_text(content, encoding="utf-8")
        print(json.dumps(comparisons, indent=2))
    else:
        print(content, end="")


if __name__ == "__main__":
    main()
