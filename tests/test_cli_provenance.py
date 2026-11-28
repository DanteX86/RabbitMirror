"""Parser exports must retain excluded evidence alongside usable event records."""

import json
from inspect import signature
from pathlib import Path

import pandas as pd
import pytest
import yaml
from click.testing import CliRunner

from rabbitmirror.cli import cli


@pytest.fixture
def cli_runner():
    """Keep warning stderr separate from machine-readable stdout on Click 8.x."""
    if "mix_stderr" in signature(CliRunner).parameters:
        # Click 8.1 combines streams unless explicitly told not to.
        return CliRunner(mix_stderr=False)
    # Click 8.2+ always records stdout and stderr separately.
    return CliRunner()


@pytest.fixture
def mixed_history(tmp_path):
    history = tmp_path / "history.html"
    history.write_text(
        '<html><body><div class="content-cell">'
        '<a href="https://www.youtube.com/watch?v=valid">Valid event</a>'
        '<div class="mdl-typography--caption">2023-12-15T14:00:00Z</div>'
        '</div><div class="content-cell">'
        '<a href="https://www.youtube.com/watch?v=missing">Missing event time</a>'
        "</div></body></html>",
        encoding="utf-8",
    )
    return history


@pytest.mark.parametrize("export_format", ["json", "yaml"])
def test_structured_export_retains_exclusions(
    mixed_history, tmp_path, export_format, cli_runner
):
    output = tmp_path / f"parsed.{export_format}"
    result = cli_runner.invoke(
        cli,
        [
            "process",
            "parse",
            str(mixed_history),
            "youtube",
            "--output",
            str(output),
            "--format",
            export_format,
        ],
    )
    assert result.exit_code == 0, result.output
    payload = yaml.safe_load(output.read_text(encoding="utf-8"))
    assert len(payload["entries"]) == 1
    assert payload["excluded_entries"][0]["timestamp"] is None
    assert payload["excluded_entries"][0]["title"] == "Missing event time"
    assert payload["metadata"]["excluded_entries_count"] == 1
    assert payload["metadata"]["total_entries"] == 2
    assert payload["metadata"]["warnings"]
    assert "1 entries excluded from analysis" in result.stderr


@pytest.mark.parametrize("export_format,extension", [("csv", "csv"), ("excel", "xlsx")])
def test_tabular_export_writes_provenance_sidecar(
    mixed_history, tmp_path, export_format, extension, cli_runner
):
    output = tmp_path / f"parsed.{extension}"
    result = cli_runner.invoke(
        cli,
        [
            "process",
            "parse",
            str(mixed_history),
            "youtube",
            "--output",
            str(output),
            "--format",
            export_format,
        ],
    )
    assert result.exit_code == 0, result.output
    if export_format == "csv":
        rows = pd.read_csv(output)
    else:
        rows = pd.read_excel(output)
    assert len(rows) == 1
    provenance = tmp_path / "parsed.provenance.json"
    payload = json.loads(provenance.read_text(encoding="utf-8"))
    assert len(payload["excluded_entries"]) == 1
    assert payload["excluded_entries"][0]["timestamp_status"] == "missing"
    assert str(provenance) in result.stderr


def test_parse_stdout_is_complete_json(mixed_history, cli_runner):
    result = cli_runner.invoke(cli, ["process", "parse", str(mixed_history), "youtube"])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert len(payload["entries"]) == 1
    assert len(payload["excluded_entries"]) == 1


def test_batch_relative_output_preserves_provenance(
    mixed_history, tmp_path, monkeypatch, cli_runner
):
    monkeypatch.chdir(tmp_path)
    result = cli_runner.invoke(
        cli,
        [
            "process",
            "batch-process",
            ".",
            "--output-dir",
            "processed",
            "--format",
            "json",
        ],
    )
    assert result.exit_code == 0, result.output
    payload = json.loads(
        (tmp_path / "processed/history.json").read_text(encoding="utf-8")
    )
    assert len(payload["excluded_entries"]) == 1
    assert not (tmp_path / "exports/processed/history.json").exists()


def test_readme_parse_command_defaults_to_youtube(mixed_history, tmp_path, cli_runner):
    output = tmp_path / "parsed.json"
    result = cli_runner.invoke(
        cli, ["process", "parse", str(mixed_history), "--output", str(output)]
    )
    assert result.exit_code == 0, result.output
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["metadata"]["platform"] == "youtube"
    assert len(payload["excluded_entries"]) == 1


def test_all_undated_records_are_retained_in_json_export(tmp_path, cli_runner):
    history = tmp_path / "undated.html"
    history.write_text(
        '<html><body><div class="content-cell">'
        '<a href="https://www.youtube.com/watch?v=missing">Undated event</a>'
        "</div></body></html>",
        encoding="utf-8",
    )
    output = tmp_path / "undated.json"
    result = cli_runner.invoke(
        cli, ["process", "parse", str(history), "--output", str(output)]
    )
    assert result.exit_code == 0, result.output
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["entries"] == []
    assert payload["excluded_entries"][0]["timestamp"] is None
    assert payload["excluded_entries"][0]["title"] == "Undated event"
    assert payload["metadata"]["total_entries"] == 1
    assert payload["metadata"]["successful_entries"] == 0
    assert payload["metadata"]["failed_entries"] == 1
    assert "0 dated entries remain" in result.stderr


@pytest.mark.parametrize(
    "command",
    ["cluster", "detect-patterns", "analyze-suppression", "simulate", "trend-analysis"],
)
def test_analysis_export_preserves_full_source_provenance(
    tmp_path, command, cli_runner
):
    history = Path(__file__).parent / "fixtures/timestamp_provenance.html"
    output = tmp_path / f"{command}.json"
    arguments = ["analyze", command, str(history), "--output", str(output)]
    if command == "simulate":
        arguments.extend(["--seed", "7", "--duration", "1"])
    result = cli_runner.invoke(cli, arguments)
    assert result.exit_code == 0, result.output
    assert output.exists(), result.output
    sidecar = output.with_name(f"{output.stem}.provenance.json")
    payload = json.loads(sidecar.read_text(encoding="utf-8"))
    assert payload["metadata"]["total_entries"] == 11
    assert payload["metadata"]["successful_entries"] == 7
    assert payload["metadata"]["excluded_entries_count"] == 4
    assert len(payload["entries"]) == 7
    excluded = {entry["title"]: entry for entry in payload["excluded_entries"]}
    assert set(excluded) == {"missing", "empty", "unknown", "invalid"}
    assert excluded["missing"]["timestamp_raw"] is None
    assert excluded["invalid"]["timestamp_raw"] == "not a timestamp"
    assert "7 accepted of 11 source entries; 4 excluded" in result.stderr
    assert str(sidecar) in result.stderr


def test_analysis_stdout_warns_without_claiming_an_export(mixed_history, cli_runner):
    result = cli_runner.invoke(cli, ["analyze", "cluster", str(mixed_history)])
    assert result.exit_code == 0, result.output
    assert "1 entries excluded from analysis" in result.stderr
    assert "Original evidence remains in the input file" in result.stderr
    assert "saved to" not in result.stderr
