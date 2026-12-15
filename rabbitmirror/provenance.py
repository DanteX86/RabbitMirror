"""Shared parser provenance payload for command-line, terminal, and web exports."""

from typing import Any, Dict

from .parsers.base_parser import ParserResult


def parser_export_payload(result: ParserResult) -> Dict[str, Any]:
    """Keep accepted records, excluded evidence, and parsing context together."""
    excluded_entries = getattr(result, "excluded_entries", [])
    metadata = {
        name: getattr(result, name, None)
        for name in (
            "platform",
            "parser_version",
            "total_entries",
            "successful_entries",
            "failed_entries",
            "processing_time",
            "file_size",
            "source_sha256",
            "encoding_used",
            "date_range",
            "categories",
        )
    }
    metadata["excluded_entries_count"] = len(excluded_entries)
    metadata["warnings"] = getattr(result, "warnings", None) or []
    return {
        "entries": result.entries,
        "excluded_entries": excluded_entries,
        "metadata": metadata,
    }
