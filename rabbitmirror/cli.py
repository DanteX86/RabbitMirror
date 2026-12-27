#!/usr/bin/env python3

import hashlib
import json
import os
import shutil
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from typing import TYPE_CHECKING, Any, Dict, Optional, Protocol, Tuple

import click

# Both runtime bases implement click.Group; the optional extension adds aliases.
if TYPE_CHECKING:
    from click import Group as _AliasedBase
else:
    try:
        from click_aliases import ClickAliasedGroup as _AliasedBase
    except ModuleNotFoundError:
        from click import Group as _AliasedBase

from . import __version__
from .activity_change import ActivityChange
from .activity_counts import ActivityCounts
from .cluster_engine import ClusterEngine
from .config_manager import ConfigManager
from .exceptions import RabbitMirrorError, create_error_context, format_error_message
from .fading_interests import FadingInterests, render_text
from .parser import HistoryParser
from .parsers.base_parser import ParserResult
from .parsers.youtube_parser import TIMEZONE_VARIABLE, load_timezone
from .profile_simulator import ProfileSimulator
from .provenance import parser_export_payload as _parser_export_payload


class _ErrorLogger(Protocol):
    def log_error(
        self, error_type: str, error: Any, context: Optional[Dict[str, Any]] = None
    ) -> None: ...


# Optional logger dependency; provide no-op fallback if unavailable.
symbolic_logger: _ErrorLogger
try:
    from .symbolic_logger import SymbolicLogger

    symbolic_logger = SymbolicLogger()
except Exception:

    class _NoOpLogger:
        def log_error(
            self,
            error_type: str,
            error: Any,
            context: Optional[Dict[str, Any]] = None,
        ) -> None:
            return None

    symbolic_logger = _NoOpLogger()


class AliasedGroup(_AliasedBase):
    def get_command(self, ctx, cmd_name):
        # Try to get builtin commands first
        rv = click.Group.get_command(self, ctx, cmd_name)
        if rv is not None:
            return rv
        # If alias support is available, defer to base class; otherwise re-check default group
        try:
            return super().get_command(ctx, cmd_name)
        except Exception:
            return click.Group.get_command(self, ctx, cmd_name)


@click.group(cls=AliasedGroup, invoke_without_command=True)
@click.version_option(version=__version__, prog_name="RabbitMirror")
@click.option(
    "--timezone",
    envvar=TIMEZONE_VARIABLE,
    help="Your time zone, such as America/New_York. Corrects summer times in "
    "Takeout files that use winter time all year.",
)
@click.pass_context
def cli(ctx, timezone):
    """RabbitMirror - Advanced YouTube Watch History Analysis Tool

    Analyze and understand your YouTube watch history patterns.
    """
    if timezone:
        try:
            load_timezone(timezone)
        except ValueError as e:
            raise click.BadParameter(str(e), param_hint="--timezone") from e
        # Every parser reads this, including those in the TUI.
        previous = os.environ.get(TIMEZONE_VARIABLE)
        os.environ[TIMEZONE_VARIABLE] = timezone

        def restore() -> None:
            if previous is None:
                os.environ.pop(TIMEZONE_VARIABLE, None)
            else:
                os.environ[TIMEZONE_VARIABLE] = previous

        ctx.call_on_close(restore)

    # If no subcommand is provided, show help and exit 0 (not an error)
    if ctx.invoked_subcommand is None:
        click.echo(ctx.get_help())
        ctx.exit(0)


# Data Processing Commands Group
@cli.group("process", help="Commands for data processing", invoke_without_command=True)
@click.pass_context
def process_group(ctx):
    if ctx.invoked_subcommand is None:
        click.echo(ctx.get_help())
        ctx.exit(0)


# Analysis Commands Group
@cli.group("analyze", help="Commands for data analysis", invoke_without_command=True)
@click.pass_context
def analyze_group(ctx):
    if ctx.invoked_subcommand is None:
        click.echo(ctx.get_help())
        ctx.exit(0)


# Report Commands Group
@cli.group("report", help="Commands for report generation", invoke_without_command=True)
@click.pass_context
def report_group(ctx):
    if ctx.invoked_subcommand is None:
        click.echo(ctx.get_help())
        ctx.exit(0)


# Utility Commands Group
@cli.group("utils", help="Utility commands", invoke_without_command=True)
@click.pass_context
def utils_group(ctx):
    if ctx.invoked_subcommand is None:
        click.echo(ctx.get_help())
        ctx.exit(0)


# Configuration Commands Group
@cli.group("config", help="Configuration commands", invoke_without_command=True)
@click.option("--config", type=click.Path(), help="Path to custom config file")
@click.pass_context
def config_group(ctx, config: Optional[str]):
    """Configuration commands with optional config file path."""
    # Store config path in context for child commands
    ctx.ensure_object(dict)
    ctx.obj["config_path"] = config
    # If invoked without a subcommand, show help and exit 0
    if ctx.invoked_subcommand is None:
        click.echo(ctx.get_help())
        ctx.exit(0)


# TUI Command
@cli.command(name="tui")
@click.option(
    "--theme", type=click.Choice(["dark", "light"]), default="dark", help="TUI theme"
)
def tui_command(theme: str):
    """Launch the Terminal User Interface (TUI)."""
    try:
        from .tui import main as tui_main  # pylint: disable=import-outside-toplevel

        # Set theme (if needed)
        if theme == "light":
            # Light theme configuration could be added here
            pass

        click.echo("🐰 Launching RabbitMirror TUI...")
        tui_main()

    except ImportError as e:
        click.echo(f"❌ TUI dependencies not available: {str(e)}", err=True)
        click.echo("Install TUI dependencies with: pip install textual rich", err=True)
        raise SystemExit(1) from e
    except Exception as e:
        symbolic_logger.log_error("tui_error", str(e))
        click.echo(f"❌ Failed to launch TUI: {str(e)}", err=True)
        raise SystemExit(1) from e


def _report_parser_warnings(result: ParserResult) -> None:
    # Records that are not video views have their own parser warning below.
    undated_count = sum(
        entry.get("exclusion_reason") != "not_a_video"
        for entry in getattr(result, "excluded_entries", [])
    )
    if undated_count:
        click.echo(
            f"Warning: {undated_count} entries excluded from analysis because their "
            f"event times could not be established; {len(result.entries)} dated "
            "entries remain. Original evidence remains in the input file. "
            "Parsing exports preserve excluded records and their provenance.",
            err=True,
        )
    for warning in getattr(result, "warnings", None) or []:
        # The warning above already covers entries without a usable event time.
        if not (undated_count and "invalid event timestamps" in warning):
            click.echo(f"Warning: {warning}", err=True)


def _artifact_digest(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _publish_pair(
    artifact: Path, destination: Path, evidence: Path, companion: Path
) -> None:
    """Restore the previous companion if the final rename fails."""
    previous = None
    if companion.exists():
        with NamedTemporaryFile(dir=companion.parent, delete=False) as backup:
            previous = Path(backup.name)
    try:
        if previous is not None:
            shutil.copy2(companion, previous)
        evidence.replace(companion)
    except OSError:
        if previous is not None:
            previous.unlink(missing_ok=True)
        raise
    try:
        artifact.replace(destination)
    except OSError:
        if previous is None:
            companion.unlink()
        else:
            # The backup stays outside staging if recovery itself fails.
            previous.replace(companion)
        raise
    if previous is not None:
        previous.unlink()


def _write_export(
    data: Dict[str, Any],
    output_path: Path,
    output_format: str,
    source: Path,
    payload: Optional[Dict[str, Any]] = None,
) -> Tuple[str, Optional[str]]:
    """Finish serialization and hashing before touching any existing outputs."""
    from .export_formatter import ExportFormatter

    folder = output_path.parent
    folder.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=folder) as staging:
        exporter = ExportFormatter(output_dir=staging)
        artifact = Path(exporter.export_data(data, output_format, output_path.stem))
        artifact.chmod(0o600)
        destination = folder / artifact.name
        companion = folder / f"{output_path.stem}.provenance.json"
        targets = [destination] if payload is None else [destination, companion]
        for path in targets:
            if path.is_symlink() or (path.exists() and not path.is_file()):
                raise click.ClickException(f"Expected a regular output file: {path}")
            if path.exists() and path.samefile(source):
                raise click.ClickException("Export would overwrite its source")
        if payload is None:
            artifact.replace(destination)
            return str(destination), None
        payload["metadata"]["artifact_sha256"] = _artifact_digest(str(artifact))
        evidence = Path(exporter.export_data(payload, "json", companion.stem))
        evidence.chmod(0o600)
        _publish_pair(artifact, destination, evidence, companion)
        return str(destination), str(companion)


def _export_parser_result(
    result: ParserResult, output_path: Path, output_format: str, source: Path
) -> str:
    payload = _parser_export_payload(result)
    output_file, provenance_file = _write_export(
        payload,
        output_path,
        output_format,
        source,
        payload if output_format in ("csv", "excel") else None,
    )
    if provenance_file is not None:
        click.echo(
            "Tabular output contains accepted entries. Complete metadata and "
            f"excluded records saved to {provenance_file}",
            err=True,
        )
    return output_file


def _export_analysis_result(
    data: Dict[str, Any],
    result: ParserResult,
    output_path: Path,
    output_format: str,
    source: Path,
) -> str:
    """Keep the source denominator and excluded evidence beside an analysis."""
    output_file, provenance_file = _write_export(
        data, output_path, output_format, source, _parser_export_payload(result)
    )
    click.echo(
        f"Analysis input: {len(result.entries)} accepted of "
        f"{getattr(result, 'total_entries', len(result.entries))} source entries; "
        f"{len(getattr(result, 'excluded_entries', []))} excluded. "
        f"Complete parsing provenance saved to {provenance_file}",
        err=True,
    )
    return output_file


@process_group.command(name="parse")
@click.argument("history_file", type=click.Path(exists=True))
@click.argument("platform", type=str, required=False, default="youtube")
@click.option("--output", "-o", type=click.Path(), help="Output file for parsed data")
@click.option(
    "--format",
    "-f",
    "output_format",
    type=click.Choice(["json", "csv", "yaml", "excel"]),
    default="json",
)
@click.option("--verbose", "-v", is_flag=True, help="Enable verbose output")
def parse(
    history_file: str,
    platform: str,
    output: Optional[str],
    output_format: str,
    verbose: bool = False,
):
    """Parse a history file from the specified platform.

    PLATFORM defaults to youtube when omitted.
    """
    try:
        parser = HistoryParser(history_file, platform)
        result = parser.parse()
        _report_parser_warnings(result)

        if output:
            output_file = _export_parser_result(
                result, Path(output), output_format, Path(history_file)
            )
            click.echo(f"✅ Exported {len(result.entries)} entries to {output_file}")
        else:
            click.echo(json.dumps(_parser_export_payload(result), ensure_ascii=False))

    except RabbitMirrorError as e:
        symbolic_logger.log_error("parse_error", e.to_dict())
        click.echo(f"❌ {format_error_message(e)}", err=True)
        raise SystemExit(1) from e
    except Exception as e:
        context = create_error_context("parse_history", file=history_file)
        symbolic_logger.log_error("parse_error", e, context)
        click.echo(f"❌ Unexpected error parsing history: {str(e)}", err=True)
        raise SystemExit(1) from e


@analyze_group.command(name="cluster")
@click.argument("history_file", type=click.Path(exists=True))
@click.option("--eps", type=float, default=0.3, help="DBSCAN eps parameter")
@click.option("--min-samples", type=int, default=5, help="DBSCAN min_samples parameter")
@click.option("--output", "-o", type=click.Path(), help="Output file for cluster data")
@click.option(
    "--format",
    "-f",
    "output_format",
    type=click.Choice(["json", "csv", "yaml", "excel"]),
    default="json",
)
@click.option(
    "--visualization", "-viz", is_flag=True, help="Generate cluster visualization"
)
def cluster(
    history_file: str,
    eps: float,
    min_samples: int,
    output: Optional[str],
    output_format: str,
    visualization: bool = False,
):
    """Cluster videos in watch history."""
    try:
        parser = HistoryParser(history_file, "youtube")
        result = parser.parse()
        _report_parser_warnings(result)
        entries = result.entries

        engine = ClusterEngine(eps=eps, min_samples=min_samples)
        clusters = engine.cluster_videos(entries)

        if output:
            output_file = _export_analysis_result(
                clusters, result, Path(output), output_format, Path(history_file)
            )
            click.echo(f"✅ Exported cluster analysis to {output_file}")
        else:
            click.echo(clusters)

    except RabbitMirrorError as e:
        symbolic_logger.log_error("cluster_error", e.to_dict())
        click.echo(f"❌ {format_error_message(e)}", err=True)
        raise SystemExit(1) from e
    except Exception as e:
        context = create_error_context("cluster_videos", file=history_file)
        symbolic_logger.log_error("cluster_error", e, context)
        click.echo(f"❌ Unexpected error clustering videos: {str(e)}", err=True)
        raise SystemExit(1) from e


@analyze_group.command(name="activity-change")
@click.argument("history_file", type=click.Path(exists=True))
@click.option(
    "--period",
    type=click.IntRange(min=1),
    default=30,
    show_default=True,
    help="Length in days of each compared period",
)
@click.option("--output", "-o", type=click.Path(), help="Output file for the result")
@click.option(
    "--format",
    "-f",
    "output_format",
    type=click.Choice(["json", "csv", "yaml", "excel"]),
    default="json",
)
def activity_change(
    history_file: str,
    period: int,
    output: Optional[str],
    output_format: str,
):
    """Compare recorded viewing in the last two periods.

    Describes changes in what was watched. It cannot show suppression or
    explain why viewing changed.
    """
    try:
        parser = HistoryParser(history_file, "youtube")
        result = parser.parse()
        _report_parser_warnings(result)

        results = ActivityChange(period_days=period).compare(result.entries)

        if output:
            output_file = _export_analysis_result(
                results, result, Path(output), output_format, Path(history_file)
            )
            click.echo(f"✅ Exported activity comparison to {output_file}")
        else:
            click.echo(results)

    except RabbitMirrorError as e:
        symbolic_logger.log_error("activity_change_error", e.to_dict())
        click.echo(f"❌ {format_error_message(e)}", err=True)
        raise SystemExit(1) from e
    except Exception as e:
        context = create_error_context("activity_change", file=history_file)
        symbolic_logger.log_error("activity_change_error", e, context)
        click.echo(f"❌ Unexpected error comparing activity: {str(e)}", err=True)
        raise SystemExit(1) from e


@analyze_group.command(name="fading-interests")
@click.argument("history_file", type=click.Path(exists=True))
@click.option(
    "--weeks",
    type=click.IntRange(min=2),
    default=4,
    show_default=True,
    help="Length in weeks of each compared period",
)
@click.option(
    "--topics",
    type=click.Path(exists=True, dir_okay=False),
    help="JSON file mapping channel names to topics; default: one topic per channel",
)
@click.option("--records", is_flag=True, help="List the videos behind each finding")
@click.option("--output", "-o", type=click.Path(), help="Save the full result as JSON")
def fading_interests(
    history_file: str,
    weeks: int,
    topics: Optional[str],
    records: bool,
    output: Optional[str],
):
    """Show which regular viewing has faded and which is new.

    Separates regular viewing from short bursts. It cannot explain why viewing
    changed.
    """
    try:
        topic_map = None
        if topics:
            topic_map = json.loads(Path(topics).read_text(encoding="utf-8"))
            if not isinstance(topic_map, dict) or not all(
                isinstance(topic, str) and topic for topic in topic_map.values()
            ):
                raise click.ClickException(
                    "The topic file must be a JSON object of channel names to topics"
                )

        result = HistoryParser(history_file, "youtube").parse()
        _report_parser_warnings(result)
        comparison = FadingInterests(weeks, topic_map).compare(
            result.entries, result.total_entries - len(result.entries)
        )
        click.echo(render_text(comparison, show_records=records))

        if output:
            output_file = _export_analysis_result(
                comparison, result, Path(output), "json", Path(history_file)
            )
            click.echo(f"✅ Exported comparison to {output_file}")

    except click.ClickException:
        raise
    except RabbitMirrorError as e:
        symbolic_logger.log_error("fading_interests_error", e.to_dict())
        click.echo(f"❌ {format_error_message(e)}", err=True)
        raise SystemExit(1) from e
    except Exception as e:
        context = create_error_context("fading_interests", file=history_file)
        symbolic_logger.log_error("fading_interests_error", e, context)
        click.echo(f"❌ Unexpected error comparing interests: {str(e)}", err=True)
        raise SystemExit(1) from e


@analyze_group.command(
    name="analyze-suppression",
    hidden=True,
    context_settings={"ignore_unknown_options": True},
)
@click.argument("arguments", nargs=-1, type=click.UNPROCESSED)
def analyze_suppression(arguments: tuple):
    """Explain that the suppression score was removed."""
    raise click.ClickException(
        "analyze-suppression was removed: its score stayed at or near zero "
        "whatever the history contained, and a watch history cannot show "
        "suppression. Discard earlier scores. To compare recorded viewing between "
        "two periods, use: rabbitmirror analyze activity-change. To see which "
        "regular viewing has faded, use: rabbitmirror analyze fading-interests"
    )


@analyze_group.command(name="activity-counts")
@click.argument("history_file", type=click.Path(exists=True))
@click.option(
    "--rapid-minutes",
    type=click.FloatRange(min=0, min_open=True),
    default=5,
    show_default=True,
    help="Count a view as rapid when it starts within this many minutes of the last",
)
@click.option(
    "--session-gap",
    type=click.FloatRange(min=0, min_open=True),
    default=30,
    show_default=True,
    help="Start a new session after a gap longer than this many minutes",
)
@click.option("--output", "-o", type=click.Path(), help="Output file for the counts")
@click.option(
    "--format",
    "-f",
    "output_format",
    type=click.Choice(["json", "csv", "yaml", "excel"]),
    default="json",
)
def activity_counts(
    history_file: str,
    rapid_minutes: float,
    session_gap: float,
    output: Optional[str],
    output_format: str,
):
    """Count repeats, rapid starts, sessions and viewing times.

    These describe recorded viewing. They are not evidence of automation or
    manipulation.
    """
    try:
        parser = HistoryParser(history_file, "youtube")
        result = parser.parse()
        _report_parser_warnings(result)

        counts = ActivityCounts(rapid_minutes, session_gap).count(result.entries)

        if output:
            output_file = _export_analysis_result(
                counts, result, Path(output), output_format, Path(history_file)
            )
            click.echo(f"✅ Exported activity counts to {output_file}")
        else:
            click.echo(counts)

    except RabbitMirrorError as e:
        symbolic_logger.log_error("activity_counts_error", e.to_dict())
        click.echo(f"❌ {format_error_message(e)}", err=True)
        raise SystemExit(1) from e
    except Exception as e:
        context = create_error_context("activity_counts", file=history_file)
        symbolic_logger.log_error("activity_counts_error", e, context)
        click.echo(f"❌ Unexpected error counting activity: {str(e)}", err=True)
        raise SystemExit(1) from e


@analyze_group.command(
    name="detect-patterns",
    hidden=True,
    context_settings={"ignore_unknown_options": True},
)
@click.argument("arguments", nargs=-1, type=click.UNPROCESSED)
def detect_patterns(arguments: tuple):
    """Explain that the pattern risk score was removed."""
    raise click.ClickException(
        "detect-patterns was removed: its risk score fell below zero for ordinary "
        "histories and ranked people replaying music above histories containing "
        "automated viewing. Discard earlier scores and confidence values. For plain "
        "counts, use: rabbitmirror analyze activity-counts"
    )


@analyze_group.command(name="simulate")
@click.argument("history_file", type=click.Path(exists=True))
@click.option("--duration", type=int, default=30, help="Simulation duration in days")
@click.option("--seed", type=int, help="Random seed for simulation")
@click.option(
    "--output", "-o", type=click.Path(), help="Output file for simulated profile"
)
@click.option(
    "--format",
    "-f",
    "output_format",
    type=click.Choice(["json", "csv", "yaml", "excel"]),
    default="json",
)
@click.option(
    "--profile-type",
    "-pt",
    type=click.Choice(["regular", "binge", "sporadic"]),
    default="regular",
)
@click.option(
    "--intensity", "-i", type=float, default=1.0, help="Simulation intensity multiplier"
)
def simulate(
    history_file: str,
    duration: int,
    seed: Optional[int],
    output: Optional[str],
    output_format: str,
    profile_type: str = "regular",
    intensity: float = 1.0,
):
    """Simulate a watch history profile."""
    try:
        parser = HistoryParser(history_file, "youtube")
        result = parser.parse()
        _report_parser_warnings(result)
        entries = result.entries

        simulator = ProfileSimulator(seed=seed)
        simulated_profile = simulator.simulate_profile(entries, duration_days=duration)

        if output:
            output_file = _export_analysis_result(
                {"simulated_entries": simulated_profile},
                result,
                Path(output),
                output_format,
                Path(history_file),
            )
            click.echo(f"✅ Exported simulated profile to {output_file}")
        else:
            click.echo(simulated_profile)

    except (FileNotFoundError, ValueError, json.JSONDecodeError) as e:
        symbolic_logger.log_error("simulation_error", e)
        click.echo(f"❌ Error simulating profile: {str(e)}", err=True)


@report_group.command(name="generate-report")
@click.argument("data_file", type=click.Path(exists=True))
@click.argument("template_file", type=click.Path(exists=True))
@click.argument("output_file", type=click.Path())
@click.option(
    "--format",
    "-f",
    "out_format",
    type=click.Choice(["html", "pdf", "md"]),
    default="html",
)
@click.option("--theme", "-t", type=click.Choice(["light", "dark"]), default="light")
@click.option("--include-viz", "-v", is_flag=True, help="Include visualizations")
@click.option(
    "--provenance",
    type=click.Path(exists=True, dir_okay=False),
    help="Explicit parsing companion JSON for a tabular or analysis export.",
)
def generate_report(
    data_file: str,
    template_file: str,
    output_file: str,
    out_format: str,  # CLI option '--format' bound to parameter name
    theme: str,
    include_viz: bool,
    provenance: Optional[str] = None,
):
    """Generate a report using a template.

    The current implementation renders an HTML template via Jinja2. The
    'format', 'theme', and 'include_viz' parameters are accepted for CLI
    compatibility and future use, but are not required by the renderer yet.
    """
    try:
        # Load data from file
        from .export_formatter import ExportFormatter
        from .report_generator import ReportGenerator

        exporter = ExportFormatter()
        destination = Path(output_file)
        for source in (data_file, template_file, provenance):
            if source and destination.exists() and destination.samefile(source):
                raise ValueError("Report output would overwrite an input file")
        companion = None
        expected = None
        if provenance:
            companion = exporter.load_data(provenance)
            meta = companion.get("metadata") if isinstance(companion, dict) else None
            if (
                not isinstance(meta, dict)
                or "excluded_entries" not in companion
                or not isinstance(meta.get("artifact_sha256"), str)
            ):
                raise ValueError("Companion does not match the selected export")
            expected = meta["artifact_sha256"]
        data = exporter.load_data(data_file, expected_sha256=expected)
        if provenance:
            if (
                not isinstance(data, dict)
                or "provenance" in data
                or "excluded_entries" in data
            ):
                raise ValueError("Expected a separate tabular or analysis export")

        # Generate report
        template_path = Path(template_file)
        generator = ReportGenerator(template_dir=str(template_path.parent))
        template_name = template_path.name
        generator.generate_report(data, template_name, output_file, companion=companion)
        click.echo(f"✅ Generated report at {output_file}")

    except (
        RabbitMirrorError,
        FileNotFoundError,
        ValueError,
        json.JSONDecodeError,
    ) as e:
        symbolic_logger.log_error("report_generation_error", e)
        raise click.ClickException(f"Error generating report: {e}") from e


# New Commands
@process_group.command(name="batch-process")
@click.argument("input_dir", type=click.Path(exists=True))
@click.option("--output-dir", "-o", type=click.Path(), help="Output directory")
@click.option(
    "--format",
    "-f",
    "output_format",
    type=click.Choice(["json", "csv", "yaml", "excel"]),
    default="json",
)
@click.option("--recursive", "-r", is_flag=True, help="Process directories recursively")
def batch_process(
    input_dir: str, output_dir: Optional[str], output_format: str, recursive: bool
):
    """Process multiple history files in a directory."""
    try:
        input_path = Path(input_dir)
        output_path = Path(output_dir) if output_dir else Path("processed_output")
        output_path.mkdir(parents=True, exist_ok=True)

        # Find all HTML files
        pattern = "**/*.html" if recursive else "*.html"
        history_files = list(input_path.glob(pattern))

        if not history_files:
            click.echo("❌ No history files found in the specified directory")
            return

        total_processed = 0
        with click.progressbar(history_files, label="Processing files") as files:
            for file_path in files:
                try:
                    # Parse file
                    parser = HistoryParser(str(file_path), "youtube")
                    result = parser.parse()
                    _report_parser_warnings(result)

                    # Generate output filename
                    relative_path = file_path.relative_to(input_path)
                    output_file = output_path / relative_path.with_suffix(
                        f".{output_format}"
                    )
                    output_file.parent.mkdir(parents=True, exist_ok=True)

                    # Export data
                    _export_parser_result(result, output_file, output_format, file_path)
                    total_processed += 1

                except (FileNotFoundError, ValueError, json.JSONDecodeError) as e:
                    symbolic_logger.log_error(
                        "batch_process_error", e, {"file": str(file_path)}
                    )
                    click.echo(f"\n❌ Error processing {file_path}: {str(e)}", err=True)

        click.echo(f"\n✅ Successfully processed {total_processed} files")
        if total_processed < len(history_files):
            click.echo(
                f"⚠️  Failed to process {len(history_files) - total_processed} files"
            )

    except (FileNotFoundError, ValueError, json.JSONDecodeError, OSError) as e:
        symbolic_logger.log_error("batch_process_error", e)
        click.echo(f"❌ Error during batch processing: {str(e)}", err=True)

    # @analyze_group.command(name='compare-profiles', aliases=['cp', 'compare'])
    # @click.argument('profile1', type=click.Path(exists=True))
    # @click.argument('profile2', type=click.Path(exists=True))
    # @click.option('--metrics', '-m', multiple=True,
    #               help='Specific metrics to compare')
    # @click.option('--output', '-o', type=click.Path(),
    #               help='Output file for comparison')
    # @click.option('--format', '-f',
    #               type=click.Choice(['json', 'csv', 'yaml', 'excel']),
    #               default='json')
    # def compare_profiles(profile1: str, profile2: str, metrics: List[str],
    #                      output: Optional[str], format: str):
    #     """Compare two watch history profiles."""
    #     try:
    #         comparator = ProfileComparator()
    #         comparison = comparator.compare_profiles(profile1, profile2, metrics)
    #
    #        # Print summary
    #        click.echo(f"\nProfile Comparison Results:")
    #        click.echo(f"Overall Similarity Score: {comparison.similarity_score:.2f}")
    #
    #        # Print metrics
    #        click.echo("\nDetailed Metrics:")
    #        for metric in comparison.metrics:
    #            click.echo(f"- {metric.name}: {metric.value:.2f}")
    #            if metric.details:
    #                for key, value in metric.details.items():
    #                    click.echo(f"  * {key}: {value}")
    #
    #        # Print patterns
    #        click.echo("\nCommon Patterns:")
    #        for category, patterns in comparison.common_patterns.items():
    #            if patterns:  # Only show non-empty categories
    #                click.echo(f"- {category}:")
    #                for pattern in patterns[:5]:  # Show top 5 patterns
    #                    click.echo(f"  * {pattern}")
    #
    #        # Export data if output specified
    #        if output:
    #            exporter = ExportFormatter()
    #            output_file = exporter.export_data(
    #                {
    #                    'similarity_score': comparison.similarity_score,
    #                    'metrics': [{
    #                        'name': m.name,
    #                        'value': m.value,
    #                        'details': m.details
    #                    } for m in comparison.metrics],
    #                    'common_patterns': comparison.common_patterns,
    #                    'unique_patterns': comparison.unique_patterns,
    #                    'timestamp': comparison.timestamp.isoformat()
    #                },
    #                format,
    #                Path(output).stem if output else 'profile_comparison'
    #            )
    #            click.echo(f"\n✅ Exported comparison results to {output_file}")
    #
    #    except (FileNotFoundError, ValueError, json.JSONDecodeError) as e:
    #        symbolic_logger.log_error("profile_comparison_error", e)
    #        click.echo(f"❌ Error comparing profiles: {str(e)}", err=True)


@analyze_group.command(name="trend-analysis")
@click.argument("history_file", type=click.Path(exists=True))
@click.option(
    "--period", type=click.Choice(["daily", "weekly", "monthly"]), default="daily"
)
@click.option("--metrics", "-m", multiple=True, help="Metrics to analyze")
@click.option("--output", "-o", type=click.Path(), help="Output file for trends")
@click.option(
    "--format",
    "-f",
    "output_format",
    type=click.Choice(["json", "csv", "yaml", "excel"]),
    default="json",
)
@click.option("--normalize", "-n", is_flag=True, help="Normalize trend values")
def trend_analysis(
    history_file: str,
    period: str,
    metrics: tuple,
    output: Optional[str],
    output_format: str,
    normalize: bool,
):
    """Analyze trends in watch history."""
    try:
        # Parse history file
        parser = HistoryParser(history_file, "youtube")
        result = parser.parse()
        _report_parser_warnings(result)
        entries = result.entries

        # Calculate trends
        from .trend_analyzer import TrendAnalyzer

        analyzer = TrendAnalyzer(period_type=period, normalize=normalize)
        trends = analyzer.analyze_trends(entries, list(metrics) if metrics else None)

        # Print summary
        click.echo("\n📈 Trend Analysis Results:")
        click.echo(f"Period: {period}")
        click.echo(f"Total timeframes analyzed: {len(trends['timeframes'])}")
        click.echo(
            f"Date range: {trends['date_range']['start']} to "
            f"{trends['date_range']['end']}"
        )

        # Print metric trends
        click.echo("\n📊 Metric Trends:")
        for metric, data in trends["metrics"].items():
            direction_emoji = {
                "increasing": "↗️",
                "decreasing": "↘️",
                "stable": "➡️",
            }.get(data["trend_direction"], "➡️")

            click.echo(f"\n{direction_emoji} {metric}:")
            click.echo(f"  Direction: {data['trend_direction']}")
            click.echo(f"  Strength: {data['trend_strength']:.2f}")

            # Show recent values
            if len(data["values"]) > 0:
                recent_count = min(5, len(data["values"]))
                recent_values = data["values"][-recent_count:]
                recent_timeframes = trends["timeframes"][-recent_count:]

                click.echo("  Recent values:")
                for timeframe, value in zip(recent_timeframes, recent_values):
                    click.echo(f"    {timeframe}: {value:.2f}")

        # Print significant changes
        if trends.get("significant_changes"):
            click.echo("\n⚠️  Significant Changes:")
            for change in trends["significant_changes"]:
                click.echo(f"- {change['metric']}: {change['description']}")
                click.echo(
                    f"  From {change['from_value']:.2f} to {change['to_value']:.2f}"
                )
                click.echo(f"  Period: {change['timeframe']}")
        else:
            click.echo("\n✅ No significant changes detected")

        # Print summary statistics
        summary = trends["summary"]
        if summary["trending_up"]:
            click.echo(f"\n↗️ Trending Up: {', '.join(summary['trending_up'])}")
        if summary["trending_down"]:
            click.echo(f"↘️ Trending Down: {', '.join(summary['trending_down'])}")
        if summary["stable_metrics"]:
            click.echo(f"➡️ Stable: {', '.join(summary['stable_metrics'])}")

        # Export data if output specified
        if output:
            output_file = _export_analysis_result(
                {
                    "trends": trends,
                    "metadata": {
                        "period": period,
                        "metrics": list(trends["metrics"].keys()),
                        "normalized": normalize,
                        "timestamp": datetime.now().isoformat(),
                    },
                },
                result,
                Path(output),
                output_format,
                Path(history_file),
            )
            click.echo(f"\n✅ Exported trend analysis to {output_file}")

    except (FileNotFoundError, ValueError, json.JSONDecodeError) as e:
        symbolic_logger.log_error("trend_analysis_error", e)
        click.echo(f"❌ Error analyzing trends: {str(e)}", err=True)


@report_group.command(
    name="export-dashboard", help="Export data as an interactive dashboard"
)
@click.argument("data_file", type=click.Path(exists=True))
@click.option(
    "--template",
    "-t",
    type=click.Choice(["basic", "advanced", "custom"]),
    default="basic",
)
@click.option("--output", "-o", type=click.Path(), help="Output directory")
@click.option(
    "--interactive", "-i", is_flag=True, help="Generate interactive dashboard"
)
@click.option("--theme", "-th", type=click.Choice(["light", "dark"]), default="light")
@click.option("--include-plots", "-p", is_flag=True, help="Include plot visualizations")
def export_dashboard(
    data_file: str,
    template: str,
    output: Optional[str],
    interactive: bool,
    theme: str,
    include_plots: bool,
):
    """Export data as an interactive dashboard."""
    try:
        # Load data
        from .dashboard_generator import DashboardGenerator
        from .export_formatter import ExportFormatter

        exporter = ExportFormatter()
        data = exporter.load_data(data_file)

        # Determine output path
        output_path = Path(output) if output else Path("dashboard_output")
        output_path.mkdir(parents=True, exist_ok=True)

        # Create dashboard
        dashboard = DashboardGenerator(
            template=template,
            interactive=interactive,
            theme=theme,
            include_plots=include_plots,
        )

        # Generate dashboard files
        dashboard_files = dashboard.generate_dashboard(data, output_path)

        # Print summary
        click.echo("\nDashboard Generation Complete:")
        click.echo(f"Template: {template}")
        click.echo(f"Interactive: {'Yes' if interactive else 'No'}")
        click.echo(f"Theme: {theme}")

        # List generated files
        click.echo("\nGenerated Files:")
        for file_type, file_path in dashboard_files.items():
            click.echo(f"- {file_type}: {file_path}")

        # Print instructions for viewing
        if interactive:
            click.echo("\nTo view the dashboard:")
            click.echo(f"1. Navigate to: {output_path}")
            click.echo("2. Start a local server: python -m http.server")
            click.echo("3. Open in browser: http://localhost:8000")
        else:
            click.echo(f"\nDashboard exported to: {output_path}")

    except (
        RabbitMirrorError,
        FileNotFoundError,
        ValueError,
        json.JSONDecodeError,
    ) as e:
        symbolic_logger.log_error("dashboard_export_error", e)
        click.echo(f"❌ Error exporting dashboard: {str(e)}", err=True)


@config_group.command(name="set")
@click.argument("key", type=str)
@click.argument("value", type=str)
@click.option(
    "--global/--local", "global_", default=False, help="Store in global or local config"
)
@click.pass_context
def set_config(ctx, key: str, value: str, global_: bool):
    """Set a configuration value."""
    try:
        config_path = ctx.obj.get("config_path") if ctx.obj else None
        config_manager = ConfigManager(config_path=config_path, use_global=global_)
        config_manager.set(key, value)
        click.echo(
            f"✅ Set {key} = {value} in {'global' if global_ else 'local'} config"
        )
    except (FileNotFoundError, ValueError, OSError) as e:
        symbolic_logger.log_error("config_set_error", e)
        click.echo(f"❌ Error setting config: {str(e)}", err=True)


@config_group.command(name="get")
@click.argument("key", type=str, required=False)
@click.option(
    "--global/--local",
    "is_global",
    default=False,
    help="Read from global or local config",
)
@click.pass_context
def get_config(ctx, key: Optional[str], is_global: bool):
    """Get a configuration value. If no KEY is provided, show help."""
    try:
        if key is None:
            click.echo(ctx.get_help())
            ctx.exit(0)
        config_path = ctx.obj.get("config_path") if ctx.obj else None
        config_manager = ConfigManager(config_path=config_path, use_global=is_global)
        value = config_manager.get(key)
        if value is not None:
            click.echo(f"{key} = {value}")
        else:
            click.echo(f"❌ Key '{key}' not found.", err=True)
    except (FileNotFoundError, ValueError, KeyError) as e:
        symbolic_logger.log_error("config_get_error", e)
        click.echo(f"❌ Error getting config: {str(e)}", err=True)


@config_group.command(name="list")
@click.option(
    "--global/--local", "is_global", default=False, help="List global or local config"
)
@click.option(
    "--format",
    "-f",
    "output_format",
    type=click.Choice(["text", "json", "yaml"]),
    default="text",
)
@click.pass_context
def list_config(ctx, is_global: bool, output_format: str):
    """List all configuration values."""
    try:
        config_path = ctx.obj.get("config_path") if ctx.obj else None
        config_manager = ConfigManager(config_path=config_path, use_global=is_global)
        config_list = config_manager.list(as_json=output_format == "json")
        click.echo(config_list)
    except (FileNotFoundError, ValueError, OSError) as e:
        symbolic_logger.log_error("config_list_error", e)
        click.echo(f"❌ Error listing config: {str(e)}", err=True)


@utils_group.command(name="validate")
@click.argument("file", type=click.Path(exists=True))
@click.option(
    "--schema", "-s", type=click.Path(exists=True), help="Schema file for validation"
)
@click.option(
    "--format",
    "-f",
    "output_format",
    type=click.Choice(["json", "yaml"]),
    default="json",
)
def validate_file(file: str, schema: Optional[str], output_format: str):
    """Validate a data file against a schema."""
    try:
        # Load data file
        with open(file, "r", encoding="utf-8") as f:
            if output_format == "json":
                data = json.load(f)
            else:
                try:
                    import yaml  # type: ignore
                except ModuleNotFoundError as e:
                    click.echo(
                        "❌ YAML operations require the 'PyYAML' package.", err=True
                    )
                    click.echo("Install it with: pip install pyyaml", err=True)
                    raise SystemExit(1) from e
                data = yaml.safe_load(f)

        # Import jsonschema lazily to avoid hard dependency for --help
        try:
            import jsonschema  # type: ignore
        except ModuleNotFoundError as e:
            click.echo(
                "❌ JSON schema validation requires the 'jsonschema' package.", err=True
            )
            click.echo("Install it with: pip install jsonschema", err=True)
            raise SystemExit(1) from e

        # Load custom schema if provided
        if schema:
            with open(schema, "r", encoding="utf-8") as f:
                if output_format == "json":
                    custom_schema = json.load(f)
                else:
                    try:
                        import yaml  # type: ignore
                    except ModuleNotFoundError as e:
                        click.echo(
                            "❌ YAML operations require the 'PyYAML' package.", err=True
                        )
                        click.echo("Install it with: pip install pyyaml", err=True)
                        raise SystemExit(1) from e
                    custom_schema = yaml.safe_load(f)

            # Validate against custom schema
            try:
                jsonschema.validate(instance=data, schema=custom_schema)
                click.echo(f"✅ {file} is valid against custom schema.")
            except jsonschema.exceptions.ValidationError as ve:  # type: ignore[attr-defined]
                click.echo(f"❌ Validation failed: {ve.message}")
                path_str = (
                    " -\u003e ".join(str(p) for p in ve.absolute_path)
                    if getattr(ve, "absolute_path", None)
                    else "root"
                )
                click.echo(f"   Path: {path_str}")
                return
            except jsonschema.exceptions.SchemaError as se:  # type: ignore[attr-defined]
                click.echo(
                    f"❌ Error validating file: {se.message if hasattr(se, 'message') else str(se)}"
                )
                return
        else:
            # Validate against default schemas with auto-detection
            from .schema_validator import SchemaValidator

            schema_validator = SchemaValidator()

            # Try auto-detection first
            detected_schema = schema_validator.auto_detect_schema(data)

            if detected_schema:
                # Validate against detected schema
                validation_result = schema_validator.validate_with_details(
                    data, detected_schema
                )

                if validation_result["valid"]:
                    click.echo(
                        f"✅ {file} is valid against {detected_schema} schema "
                        f"(auto-detected)."
                    )
                else:
                    click.echo(
                        f"❌ {file} failed validation against {detected_schema} schema:"
                    )
                    click.echo(f"   Error: {validation_result['error']}")
                    if validation_result.get("path"):
                        path_str = " -\u003e ".join(
                            str(p) for p in validation_result["path"]
                        )
                        click.echo(f"   Path: {path_str}")
            else:
                # Manual schema checking if auto-detection fails
                available_schemas = schema_validator.get_available_schemas()
                validation_success = False

                click.echo(
                    "⚠️  Could not auto-detect schema. Trying all available schemas..."
                )

                for schema_type in available_schemas:
                    validation_result = schema_validator.validate_with_details(
                        data, schema_type
                    )

                    if validation_result["valid"]:
                        click.echo(f"✅ {file} is valid against {schema_type} schema.")
                        validation_success = True
                        break

                if not validation_success:
                    click.echo(f"❌ {file} does not match any known schema types.")
                    click.echo(
                        f"   Available schema types: {', '.join(available_schemas)}"
                    )

                    # Show similarity scores for debugging
                    click.echo("\n   Similarity analysis:")
                    for schema_type in available_schemas[:3]:  # Show top 3
                        score = schema_validator.calculate_structure_similarity(
                            data, schema_type
                        )
                        click.echo(f"   - {schema_type}: {score}% similarity")

    except (
        FileNotFoundError,
        ValueError,
        json.JSONDecodeError,
    ) as e:
        symbolic_logger.log_error("validation_error", e)
        click.echo(f"❌ Error validating file: {str(e)}", err=True)


@utils_group.command(name="convert")
@click.argument("input_file", type=click.Path(exists=True))
@click.argument("output_format", type=click.Choice(["json", "csv", "yaml", "excel"]))
@click.option("--output", "-o", type=click.Path(), help="Output file")
def convert_file(input_file: str, output_format: str, output: Optional[str]):
    """Convert a file between formats."""
    try:
        # Load input file using ExportFormatter
        from .export_formatter import ExportFormatter

        exporter = ExportFormatter()
        data = exporter.load_data(input_file)

        # Generate output filename if not provided
        if not output:
            output = str(Path(input_file).with_suffix(f".{output_format}"))

        # Export to new format
        output_file = exporter.export_data(data, output_format, Path(output).stem)

        click.echo(f"✅ Converted {input_file} to {output_file}")

    except (
        RabbitMirrorError,
        FileNotFoundError,
        ValueError,
        json.JSONDecodeError,
    ) as e:
        symbolic_logger.log_error("conversion_error", e)
        click.echo(f"❌ Error converting file: {str(e)}", err=True)


@cli.command(name="completion", help="Output shell completion code")
@click.argument("shell", type=click.Choice(["bash", "zsh", "fish"]))
def completion(shell: str):
    """Generate shell completion script."""
    # Modern Click 8.0+ uses built-in completion
    try:
        from click.shell_completion import get_completion_class

        completion_class = get_completion_class(shell)
        complete_var = "_RABBITMIRROR_COMPLETE"
        completion_instance = completion_class(cli, {}, "rabbitmirror", complete_var)

        # Generate completion script
        script = completion_instance.source()
        click.echo(script)
    except (ImportError, AttributeError) as e:
        click.echo(f"❌ Shell completion not available for {shell}: {e}", err=True)
        raise SystemExit(1) from e


@utils_group.command(name="generate-qr")
@click.argument("data", type=str)
@click.option("--output", "-o", type=click.Path(), help="Output file for QR code")
@click.option("--size", "-s", type=int, default=10, help="QR code size")
@click.option(
    "--error-correction", "-e", type=click.Choice(["L", "M", "Q", "H"]), default="M"
)
@click.option("--color", "-c", type=str, default="black", help="QR code color")
def generate_qr(
    data: str, output: Optional[str], size: int, error_correction: str, color: str
):
    """Generate a QR code for the given data."""
    try:
        from .qr_generator import QRGenerator

        generator = QRGenerator(
            size=size, error_correction=error_correction, color=color
        )
        qr_file = generator.generate_qr(
            data, filename=Path(output).stem if output else None
        )
        click.echo(f"✅ Generated QR code at {qr_file}")

    except (ValueError, OSError) as e:
        symbolic_logger.log_error("qr_generation_error", e)
        click.echo(f"❌ Error generating QR code: {str(e)}", err=True)


def main():
    # Modern Click 8.0+ has built-in completion support
    cli()


if __name__ == "__main__":
    main()
