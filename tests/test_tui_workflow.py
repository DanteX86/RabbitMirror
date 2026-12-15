"""Exercise the real parser/analysis/report APIs through the terminal UI."""

import asyncio
import hashlib
import json
from unittest.mock import patch

from textual.widgets import DataTable, Input

from rabbitmirror.tui import RabbitMirrorTUI, ResultsViewer


def test_tui_parse_analysis_and_report(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    history = tmp_path / "history.html"
    history.write_text(
        "<html><body>"
        + "".join(
            '<div class="content-cell">'
            f'<a href="https://www.youtube.com/watch?v=video{i}">'
            "Python programming tutorial</a>"
            '<div class="mdl-typography--caption">'
            f"2023-12-15T14:{i:02d}:00+00:00</div></div>"
            for i in range(3)
        )
        + '<div class="content-cell">'
        '<a href="https://www.youtube.com/watch?v=missing">Missing event time</a>'
        "</div></body></html>",
        encoding="utf-8",
    )

    async def exercise():
        app = RabbitMirrorTUI()
        async with app.run_test():
            app.current_file = str(history)
            with patch.object(app, "notify", wraps=app.notify) as notifications:
                app.quick_parse()
                assert any(
                    "1 missing timestamp" in call.args[0]
                    and call.kwargs.get("severity") == "warning"
                    for call in notifications.call_args_list
                )
            assert isinstance(app.current_data, list)
            assert len(app.current_data) == 3
            table = app.query_one("#results-table", DataTable)
            assert table.get_row_at(0) == ["Total Entries", "4"]
            assert table.get_row_at(1) == ["Accepted Entries", "3"]
            assert table.get_row_at(2) == ["Excluded Entries", "1"]

            app.quick_analysis()
            patterns = app.analysis_results["patterns"]["patterns"]
            assert len(patterns["rapid_views"]) == 2
            expected_count = sum(len(events) for events in patterns.values())
            assert table.get_row_at(0) == ["Patterns Found", str(expected_count)]
            assert table.get_row_at(1) == ["Clusters Found", "0"]

            app.query_one("#threshold-input", Input).value = "0.8"
            app.detect_patterns()
            assert isinstance(app.screen, ResultsViewer)
            assert app.screen.data["patterns"]["rapid_views"]
            app.pop_screen()

            app.generate_report()
            report = tmp_path / "rabbitmirror_report" / "index.html"
            assert report.exists()
            assert "RabbitMirror Dashboard" in report.read_text(encoding="utf-8")
            assert (report.parent / "history_dashboard.html").exists()
            provenance = json.loads(
                (report.parent / "provenance.json").read_text(encoding="utf-8")
            )
            assert (
                provenance["metadata"]["source_sha256"]
                == hashlib.sha256(history.read_bytes()).hexdigest()
            )
            assert provenance["metadata"]["total_entries"] == 4
            assert provenance["metadata"]["successful_entries"] == 3
            assert provenance["excluded_entries"][0]["title"] == "Missing event time"
            assert provenance["excluded_entries"][0]["timestamp"] is None

            # A new parse must not pair stale analysis with a different source.
            app.quick_parse()
            assert app.analysis_results == {}

    asyncio.run(exercise())
