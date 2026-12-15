"""End-to-end comparisons using only the synthetic timestamp fixture."""

import hashlib
import json
from pathlib import Path

import pytest
import yaml
from click.testing import CliRunner

from rabbitmirror.cli import cli
from rabbitmirror.parser import HistoryParser
from rabbitmirror.provenance import parser_export_payload
from rabbitmirror.report_generator import ReportGenerator

SOURCE = Path(__file__).parent / "fixtures/timestamp_provenance.html"


def invoke(*args):
    result = CliRunner().invoke(cli, list(map(str, args)))
    assert result.exit_code == 0, (result.output, result.exception)


def test_controlled_omissions_reach_rendered_report(tmp_path):
    template = tmp_path / "sample.html"
    template.write_text("<body>İ {{ entries|length }}</body>", encoding="utf-8")
    variants = [
        ("full", (), 11, 7, 4),
        ("valid_removed", (1,), 10, 6, 4),
        ("excluded_removed", (8, 9, 10, 11), 7, 7, 0),
    ]
    payloads = {}
    for name, removed, total, accepted, excluded in variants:
        source = tmp_path / f"{name}.html"
        raw = b"".join(
            line
            for line in SOURCE.read_bytes().splitlines(keepends=True)
            if not any(f"synthetic{i:02d}".encode() in line for i in removed)
        )
        source.write_bytes(raw)
        data = tmp_path / f"{name}.json"
        output = tmp_path / f"{name}-report.html"
        invoke("process", "parse", source, "--output", data)
        payload = json.loads(data.read_text(encoding="utf-8"))
        payloads[name] = payload
        meta = payload["metadata"]
        digest = hashlib.sha256(raw).hexdigest()
        assert meta["source_sha256"] == digest
        assert meta["file_size"] == len(raw)
        assert meta["total_entries"] == total
        assert meta["successful_entries"] == len(payload["entries"]) == accepted
        assert meta["failed_entries"] == len(payload["excluded_entries"]) == excluded
        invoke("report", "generate-report", data, template, output)
        html = output.read_text(encoding="utf-8")
        assert digest in html
        assert f"Detected {total} records. Accepted {accepted}." in html
        assert f"Retained exclusions {excluded}. Other failures 0." in html
        assert html.endswith("</aside></body>")
        assert "not a timestamp" not in html and str(tmp_path) not in html
    full = payloads["full"]
    assert payloads["valid_removed"]["entries"] == full["entries"][1:]
    assert payloads["valid_removed"]["excluded_entries"] == full["excluded_entries"]
    assert payloads["excluded_removed"]["entries"] == full["entries"]
    assert len({p["metadata"]["source_sha256"] for p in payloads.values()}) == 3


@pytest.mark.parametrize(
    "fmt,suffix", [("csv", "csv"), ("excel", "xlsx"), ("analysis", "json")]
)
def test_companion_and_stale_export(tmp_path, fmt, suffix):
    artifact = tmp_path / f"sample.{suffix}"
    if fmt == "analysis":
        invoke("analyze", "cluster", SOURCE, "--output", artifact)
    else:
        invoke("process", "parse", SOURCE, "--format", fmt, "--output", artifact)
    companion = tmp_path / "sample.provenance.json"
    template = tmp_path / "sample.html"
    template.write_text("<h1>Summary</h1>", encoding="utf-8")
    report = tmp_path / "summary.html"
    args = [
        "report",
        "generate-report",
        str(artifact),
        str(template),
        str(report),
        "--provenance",
        str(companion),
    ]
    invoke(*args)
    html = report.read_text(encoding="utf-8")
    assert hashlib.sha256(SOURCE.read_bytes()).hexdigest() in html
    assert "Retained exclusions 4" in html
    report.unlink()
    artifact.write_bytes(artifact.read_bytes() + b" ")
    result = CliRunner().invoke(cli, args)
    assert result.exit_code != 0
    assert "does not match" in result.output
    assert not report.exists()


def test_raw_byte_identity_and_yaml(tmp_path):
    raw = SOURCE.read_bytes().replace(b"\n", b"\r\n")
    source = tmp_path / "renamed.html"
    source.write_bytes(raw)
    output = tmp_path / "parsed.yaml"
    invoke("process", "parse", source, "--format", "yaml", "--output", output)
    data = yaml.safe_load(output.read_text(encoding="utf-8"))
    assert data["metadata"]["source_sha256"] == hashlib.sha256(raw).hexdigest()
    assert data["metadata"]["file_size"] == len(raw)
    assert data["entries"] == HistoryParser(str(SOURCE)).parse().entries


def test_invalid_counts_and_legacy_identity(tmp_path):
    data = parser_export_payload(HistoryParser(str(SOURCE)).parse())
    template = tmp_path / "bare.html"
    template.write_text("Report", encoding="utf-8")
    report = tmp_path / "summary.html"
    renderer = ReportGenerator(str(tmp_path))
    del data["metadata"]["source_sha256"]
    renderer.generate_report(data, template.name, str(report))
    assert "unavailable" in report.read_text(encoding="utf-8")
    data["entries"].pop()
    with pytest.raises(ValueError, match="disagree"):
        renderer.generate_report(data, template.name, str(report))


def test_all_excluded_csv_still_reports_source(tmp_path):
    source = tmp_path / "untimed.html"
    source.write_text(
        '<div class="content-cell"><a href="/one">Private title</a></div>',
        encoding="utf-8",
    )
    table = tmp_path / "events.csv"
    invoke("process", "parse", source, "--format", "csv", "--output", table)
    template = tmp_path / "template.html"
    template.write_text("No dated rows", encoding="utf-8")
    out = tmp_path / "result.html"
    invoke(
        "report",
        "generate-report",
        table,
        template,
        out,
        "--provenance",
        tmp_path / "events.provenance.json",
    )
    html = out.read_text(encoding="utf-8")
    assert "Detected 1 record. Accepted 0. Retained exclusions 1." in html
    assert "Private title" not in html


def test_incomplete_evidence_and_overwrite_are_rejected(tmp_path):
    data = parser_export_payload(HistoryParser(str(SOURCE)).parse())
    del data["excluded_entries"]
    path = tmp_path / "data.json"
    raw = json.dumps(data)
    path.write_text(raw, encoding="utf-8")
    template = tmp_path / "template.html"
    template.write_text("Summary", encoding="utf-8")
    for dest, message in [
        (path, "overwrite"),
        (tmp_path / "report.html", "Incomplete"),
    ]:
        result = CliRunner().invoke(
            cli, ["report", "generate-report", str(path), str(template), str(dest)]
        )
        assert result.exit_code != 0 and message in result.output
    assert path.read_text(encoding="utf-8") == raw
