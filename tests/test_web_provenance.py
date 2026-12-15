"""Real uploaded HTML must retain parsing evidence in downloadable results."""

import hashlib
import io
import json
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest
import yaml
from bs4 import BeautifulSoup

from rabbitmirror.provenance import parser_export_payload
from rabbitmirror.web.app import app

FIXTURE = Path(__file__).parent / "fixtures" / "timestamp_provenance.html"


@pytest.fixture
def web_client(tmp_path, monkeypatch):
    monkeypatch.setitem(app.config, "TESTING", True)
    monkeypatch.setitem(app.config, "SECRET_KEY", "provenance-test-key")
    monkeypatch.setitem(app.config, "UPLOAD_FOLDER", str(tmp_path / "uploads"))
    monkeypatch.setitem(app.config, "EXPORT_FOLDER", str(tmp_path / "exports"))
    return app.test_client()


@pytest.fixture
def uploaded_history(web_client):
    response = web_client.post(
        "/", data={"file": (io.BytesIO(FIXTURE.read_bytes()), "timestamps.html")}
    )
    assert response.status_code == 302
    return "timestamps.html"


def assert_complete_provenance(payload):
    assert len(payload["entries"]) == 7
    assert len(payload["excluded_entries"]) == 4
    assert (
        payload["metadata"]["source_sha256"]
        == hashlib.sha256(FIXTURE.read_bytes()).hexdigest()
    )
    assert payload["metadata"]["total_entries"] == 11
    assert payload["metadata"]["successful_entries"] == 7
    assert payload["metadata"]["failed_entries"] == 4
    assert payload["metadata"]["excluded_entries_count"] == 4
    assert payload["metadata"]["warnings"]
    excluded = {entry["title"]: entry for entry in payload["excluded_entries"]}
    assert set(excluded) == {"missing", "empty", "unknown", "invalid"}
    assert excluded["missing"]["timestamp_raw"] is None
    assert excluded["invalid"]["timestamp_raw"] == "not a timestamp"
    assert all(entry["timestamp"] is None for entry in excluded.values())


def test_analysis_page_exposes_counts_notes_and_provenance_download(
    web_client, uploaded_history
):
    response = web_client.get(f"/analyze/{uploaded_history}")
    assert response.status_code == 200
    soup = BeautifulSoup(response.data, "html.parser")
    text = soup.get_text(" ", strip=True)
    assert "Source records: 11" in text
    assert "Entries analyzed: 7" in text
    assert "Excluded event times: 4" in text
    assert "unresolved UTC offset" in text or "no resolved UTC offset" in text
    assert "not a timestamp" in text
    links = {link.get("href") for link in soup.find_all("a")}
    assert f"/export/{uploaded_history}/provenance.json" in links
    assert f"/export/{uploaded_history}/csv" in links
    assert f"/export/{uploaded_history}/excel" in links


@pytest.mark.parametrize("format", ["json", "yaml"])
def test_structured_analysis_download_embeds_complete_provenance(
    web_client, uploaded_history, format
):
    response = web_client.get(f"/export/{uploaded_history}/{format}")
    assert response.status_code == 200
    payload = yaml.safe_load(response.data)
    assert "metrics" in payload
    assert "summary" in payload
    assert_complete_provenance(payload["provenance"])
    assert "attachment" in response.headers["Content-Disposition"]
    assert response.headers["Content-Disposition"].endswith(f".{format}")


@pytest.mark.parametrize("format, extension", [("csv", "csv"), ("excel", "xlsx")])
def test_tabular_download_links_a_complete_json_companion(
    web_client, uploaded_history, format, extension
):
    response = web_client.get(f"/export/{uploaded_history}/{format}")
    assert response.status_code == 200
    assert response.headers["Content-Disposition"].endswith(f".{extension}")
    if format == "csv":
        table = pd.read_csv(io.BytesIO(response.data))
    else:
        table = pd.read_excel(io.BytesIO(response.data))
    assert not table.empty
    companion_url = f"/export/{uploaded_history}/provenance.json"
    assert companion_url in response.headers["Link"]
    assert 'rel="describedby"' in response.headers["Link"]

    companion = web_client.get(companion_url)
    assert companion.status_code == 200
    assert companion.mimetype == "application/json"
    assert "timestamps.provenance.json" in companion.headers["Content-Disposition"]
    assert_complete_provenance(json.loads(companion.data))


def test_all_excluded_upload_remains_reviewable_and_downloadable(web_client):
    content = (
        '<html><body><div class="content-cell"><a href="/one">Missing</a></div>'
        '<div class="content-cell"><a href="/two">Invalid</a>'
        '<div class="mdl-typography--caption">not a date</div></div></body></html>'
    )
    response = web_client.post(
        "/", data={"file": (io.BytesIO(content.encode()), "undated.html")}
    )
    assert response.status_code == 302
    page = web_client.get(response.location)
    assert page.status_code == 200
    assert b"Source records: 2" in page.data
    assert b"Entries analyzed: 0" in page.data
    assert b"Excluded event times: 2" in page.data

    response = web_client.get("/export/undated.html/json")
    assert response.status_code == 200
    payload = json.loads(response.data)
    assert payload["total_periods_analyzed"] == 0
    provenance = payload["provenance"]
    assert provenance["entries"] == []
    assert len(provenance["excluded_entries"]) == 2
    assert provenance["metadata"]["total_entries"] == 2
    companion = web_client.get("/export/undated.html/provenance.json")
    assert companion.status_code == 200
    assert (
        json.loads(companion.data)["excluded_entries"] == provenance["excluded_entries"]
    )


def test_shared_payload_retains_legacy_result_adapter_compatibility():
    entries = [{"title": "Legacy adapter", "timestamp": "2023-12-15T12:00:00"}]
    payload = parser_export_payload(SimpleNamespace(entries=entries))
    assert payload["entries"] == entries
    assert payload["excluded_entries"] == []
    assert payload["metadata"]["total_entries"] is None
    assert payload["metadata"]["excluded_entries_count"] == 0
    assert payload["metadata"]["warnings"] == []


def test_provenance_download_for_missing_source_reports_failure(web_client):
    response = web_client.get("/export/missing.html/provenance.json")
    assert response.status_code == 302
    assert response.location.endswith("/analyze/missing.html")
    assert "attachment" not in response.headers.get("Content-Disposition", "")
