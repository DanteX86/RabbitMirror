import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

import jinja2


def _report_evidence(data: Dict[str, Any], companion: Optional[Dict[str, Any]]) -> str:
    """Do not downgrade an incomplete parser export to an ordinary report."""
    meta = data.get("metadata")
    embedded = "excluded_entries" in data or (
        isinstance(meta, dict)
        and (
            "excluded_entries_count" in meta
            or "source_sha256" in meta
            or {"total_entries", "successful_entries", "failed_entries"} <= meta.keys()
        )
    )
    if sum((embedded, "provenance" in data, companion is not None)) > 1:
        raise ValueError("Ambiguous parsing evidence")
    if embedded:
        return _evidence_note(data)
    if companion is not None:
        return _evidence_note(companion)
    if "provenance" not in data:
        return ""
    if not isinstance(data["provenance"], dict):
        raise ValueError("Incomplete parsing evidence")
    return _evidence_note(data["provenance"])


def _evidence_note(payload: Dict[str, Any]) -> str:
    """Render counts only. Keep raw exclusions in the private source export."""
    meta = payload.get("metadata")
    if not isinstance(meta, dict) or "excluded_entries" not in payload:
        raise ValueError("Incomplete parsing evidence")
    entries = payload.get("entries")
    excluded = payload["excluded_entries"]
    total = meta.get("total_entries")
    accepted = meta.get("successful_entries")
    failed = meta.get("failed_entries")
    retained = meta.get("excluded_entries_count")
    counts = (total, accepted, failed, retained)
    if not all(type(value) is int and value >= 0 for value in counts):
        raise ValueError("Missing or invalid parser counts")
    if (
        not isinstance(entries, list)
        or not isinstance(excluded, list)
        or len(entries) != accepted
        or len(excluded) != retained
        or accepted + failed != total
        or retained > failed
    ):
        raise ValueError("Parser counts disagree with the supplied records")
    digest = meta.get("source_sha256")
    if digest is None:
        digest = "unavailable"
    elif not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("Invalid source SHA-256")
    noun = "record" if total == 1 else "records"
    return (
        '<aside aria-label="Source evidence"><h2>Source evidence</h2>'
        f"<p>Detected {total} {noun}. Accepted {accepted}. "
        f"Retained exclusions {retained}. Other failures {failed - retained}.</p>"
        f"<p>Source SHA-256 <code>{digest}</code></p>"
        "<p>Counts describe the supplied file. Export completeness is unknown.</p></aside>"
    )


class ReportGenerator:
    def __init__(self, template_dir: str = "templates"):
        self.env = jinja2.Environment(
            loader=jinja2.FileSystemLoader(template_dir),
            autoescape=jinja2.select_autoescape(["html", "xml"]),
        )

    def generate_report(
        self,
        data: Dict[str, Any],
        template_name: str,
        output_path: str,
        *,
        companion: Optional[Dict[str, Any]] = None,
    ):
        """Generate a report using the specified template and data."""
        template = self.env.get_template(template_name)

        # Add metadata to the report
        data["generated_at"] = datetime.now().isoformat()

        # Render the template
        note = _report_evidence(data, companion)
        output = template.render(**data)
        if note:
            closing = list(re.finditer(r"</body\s*>", output, flags=re.IGNORECASE))
            end = closing[-1].start() if closing else len(output)
            output = output[:end] + note + output[end:]

        # Save the report
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(output, encoding="utf-8")
