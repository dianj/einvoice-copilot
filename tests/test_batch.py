"""Batch validation (review T17.F5): many invoices or a zip at once, a per-file and per-rule summary, CSV/JSON export.
The rule engine is the same as for one invoice; no model is involved."""
import base64
import csv
import io
import zipfile

import pytest
from fastapi.testclient import TestClient

import server
from copilot import batch, config

VALID = (config.SAMPLES_DIR / "ks-b2b-valid.xml").read_bytes()
KS_04 = (config.SAMPLES_DIR / "ks-demo-old-rate-no-ksk-total.xml").read_bytes()


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def item(name: str, data: bytes) -> dict:
    return {"name": name, "data": b64(data)}


def zipped(entries: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    return buffer.getvalue()


@pytest.fixture(scope="module")
def client():
    with TestClient(server.app) as c:
        yield c


# --- reading the upload -------------------------------------------------------------------------------------------

def test_xml_files_and_the_xml_inside_a_zip_are_read():
    archive = zipped({"march/a.xml": VALID, "b.XML": KS_04, "readme.txt": b"hi", "__MACOSX/._a.xml": b"x",
                      "empty/": b""})
    entries = batch.expand([item("one.xml", VALID), item("pack.zip", archive)])
    assert [(e.name, e.error) for e in entries] == [
        ("one.xml", None), ("pack.zip/march/a.xml", None), ("pack.zip/b.XML", None)]
    assert entries[1].data == VALID


def test_other_files_are_listed_as_skipped():
    entries = batch.expand([item("notes.txt", b"hello"), item("inner.zip", zipped({"x.zip": b"PK"}))])
    assert [(e.name, e.error) for e in entries] == [("notes.txt", "Not an XML file or a .zip: skipped.")]


def test_a_file_over_the_size_limit_is_skipped_without_reading_on(monkeypatch):
    monkeypatch.setattr(config, "MAX_UPLOAD_KB", 1)
    big = b"<Invoice>" + b"x" * 2000 + b"</Invoice>"
    entries = batch.expand([item("big.xml", big), item("pack.zip", zipped({"big.xml": big, "ok.xml": b"<a/>"}))])
    assert [e.error is not None for e in entries] == [True, True, False]
    assert "larger than 1 KB" in entries[0].error


def test_a_zip_entry_that_lies_about_its_size_is_cut_off(monkeypatch):
    """A crafted zip can state a small size and unpack to much more: nothing past the stated size is read (zipfile
    stops there and the CRC check fails), and never more than the limit."""
    monkeypatch.setattr(config, "MAX_UPLOAD_KB", 1)
    archive = bytearray(zipped({"bomb.xml": b"A" * 50_000}))
    archive = archive.replace((50_000).to_bytes(4, "little"), (10).to_bytes(4, "little"))  # the stated sizes
    [entry] = batch.expand([item("bomb.zip", bytes(archive))])
    assert entry.data is None and entry.error


def test_too_many_files_is_refused(monkeypatch):
    monkeypatch.setattr(config, "MAX_BATCH_FILES", 3)
    with pytest.raises(batch.BatchError, match="at most 3"):
        batch.expand([item("p.zip", zipped({f"{i}.xml": VALID for i in range(4)}))])


def test_bad_base64_and_a_broken_zip_are_reported_per_file():
    entries = batch.expand([{"name": "a.xml", "data": "not base64!"}, item("b.zip", b"PK broken")])
    assert [e.error for e in entries] == ["Not valid base64.", "Not a readable .zip file."]


# --- the report --------------------------------------------------------------------------------------------------

def test_the_summary_counts_files_and_rules():
    entries = batch.expand([item("ok.xml", VALID), item("old-rate.xml", KS_04), item("junk.xml", b"<nope"),
                            item("notes.txt", b"x")])
    report = batch.validate_batch(entries, {"stage": "pre_clearance"})
    s = report.summary
    assert (s.files, s.valid, s.not_valid, s.unreadable, s.skipped) == (4, 1, 1, 1, 1)
    assert s.rules == {"KS-04": 1, "KS-05": 1, "XML-00": 1}
    rows = {f.name: f for f in report.files}
    assert rows["ok.xml"].valid is True and rows["old-rate.xml"].rule_ids == ["KS-04", "KS-05"]
    assert rows["junk.xml"].readable is False and rows["notes.txt"].report is None
    assert report.rule_set_version.startswith("cim-")


def test_all_samples_with_their_own_parameters_match_what_they_expect():
    report = batch.validate_samples()
    assert report.summary.files == len(list(config.SAMPLES_DIR.glob("*.xml")))
    assert report.summary.matches_expected == report.summary.files
    cleared = next(f for f in report.files if f.name == "vd-09-cleared-without-clearance-id.xml")
    assert cleared.report.stage == "cleared" and cleared.expected == ["VD-09"]


def test_csv_has_a_row_per_finding_and_no_formulas():
    entries = batch.expand([item("ok.xml", VALID), item("=HYPERLINK(1).xml", KS_04)])
    rows = list(csv.DictReader(io.StringIO(batch.to_csv(batch.validate_batch(entries, {})))))
    assert [(r["file"], r["rule_id"]) for r in rows] == [
        ("ok.xml", ""), ("'=HYPERLINK(1).xml", "KS-04"), ("'=HYPERLINK(1).xml", "KS-05")]
    assert rows[0]["verdict"] == "valid" and rows[1]["verdict"] == "not valid"
    assert rows[1]["severity"] == "error" and rows[1]["message"]


# --- over HTTP ---------------------------------------------------------------------------------------------------

def test_the_endpoint_answers_json_and_csv(client):
    body = {"files": [item("ok.xml", VALID), item("old-rate.xml", KS_04)]}
    data = client.post("/api/validate/batch?stage=pre_clearance", json=body).json()
    assert data["summary"]["valid"] == 1 and data["summary"]["not_valid"] == 1
    response = client.post("/api/validate/batch?format=csv", json=body)
    assert response.headers["content-type"].startswith("text/csv")
    assert 'filename="validation.csv"' in response.headers["content-disposition"]
    assert response.text.splitlines()[0].startswith("file,")


def test_the_endpoint_validates_the_samples(client):
    summary = client.post("/api/validate/batch", json={"samples": True}).json()["summary"]
    assert summary["matches_expected"] == summary["files"] > 50


def test_the_endpoint_refuses_a_body_over_the_limit_and_an_empty_batch(client, monkeypatch):
    monkeypatch.setattr(config, "MAX_BATCH_MB", 0.001)
    assert client.post("/api/validate/batch", json={"files": [item("ok.xml", VALID)]}).status_code == 413
    monkeypatch.setattr(config, "MAX_BATCH_MB", 20)
    assert client.post("/api/validate/batch", json={"files": []}).status_code == 422
    monkeypatch.setattr(config, "MAX_BATCH_FILES", 1)
    response = client.post("/api/validate/batch", json={"files": [item("a.xml", VALID), item("b.xml", VALID)]})
    assert response.status_code == 422 and "at most 1" in response.json()["detail"]
