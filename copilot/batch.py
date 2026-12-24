"""Batch validation (review T17.F5): many UBL invoices, or zips of them, checked by the same rule engine at once, with
a per-file and per-rule summary and a CSV export. No model is involved.

Uploads come as JSON (`{"files": [{"name", "data": base64}]}`), so the API needs no multipart parser; a `.zip` among
them is opened in memory and its `.xml` entries are read. Nothing is written to disk. Limits: MAX_BATCH_FILES files in
all, MAX_UPLOAD_KB per invoice (also for a zip entry, checked on the bytes actually read, not only on the size the zip
states: a crafted zip can state a small size and unpack to much more).

An `<name>.expected.json` next to `<name>.xml` in a zip (as in the samples and the acceptance-test kit of a ticket)
gives that invoice its own parameters and the rule ids it must give; the summary then counts the matches.
"""
import base64
import binascii
import csv
import io
import json
import zipfile
from dataclasses import dataclass
from pathlib import PurePosixPath

from pydantic import BaseModel, ConfigDict, ValidationError

from copilot import config
from copilot.rules.engine import (
    Country,
    Stage,
    TaxpayerSize,
    TransactionType,
    ValidationReport,
    rule_set_version,
    validate,
)

SKIPPED = "Not an XML file or a .zip: skipped."
BAD_EXPECTED = "Its .expected.json is not valid: skipped."
EXPECTED_MAX = 64 * 1024


class BatchError(ValueError):
    """The batch as a whole is refused (too many files)."""


@dataclass
class Entry:
    name: str
    data: bytes | None = None
    error: str | None = None
    params: dict | None = None          # from an .expected.json next to it
    expected: list[str] | None = None


class _Params(BaseModel):
    model_config = ConfigDict(extra="forbid")
    country: Country | None = None
    transaction_type: TransactionType | None = None
    stage: Stage | None = None
    taxpayer_size: TaxpayerSize | None = None


class _Expected(BaseModel):
    params: _Params = _Params()
    expected_rule_ids: list[str] = []


class BatchFile(BaseModel):
    name: str
    valid: bool | None            # None: skipped (not read)
    readable: bool                # False: not a readable UBL invoice (finding XML-00) or skipped
    rule_ids: list[str]
    error: str | None = None
    report: ValidationReport | None = None
    expected: list[str] | None = None          # samples only: the rule ids the sample expects
    matches_expected: bool | None = None


class BatchSummary(BaseModel):
    files: int
    valid: int
    not_valid: int                # readable invoices with findings
    unreadable: int               # finding XML-00
    skipped: int                  # not an invoice file, too large, bad base64
    rules: dict[str, int]         # rule id -> number of files with that finding
    with_expected: int = 0        # files that came with the rule ids they must give
    matches_expected: int | None = None


class BatchReport(BaseModel):
    summary: BatchSummary
    files: list[BatchFile]
    rule_set_version: str


def _too_large() -> str:
    return f"The invoice is larger than {config.MAX_UPLOAD_KB} KB: skipped."


def _is_xml(name: str) -> bool:
    return name.lower().endswith(".xml")


def _expected(archive: zipfile.ZipFile, info: zipfile.ZipInfo | None) -> tuple[dict, list[str]] | None:
    """(params, expected rule ids) from an .expected.json; None if it is not valid. Raises KeyError if absent."""
    if info is None:
        raise KeyError
    if info.file_size > EXPECTED_MAX:
        return None
    try:
        with archive.open(info) as member:
            raw = member.read(EXPECTED_MAX + 1)
        meta = _Expected.model_validate_json(raw) if len(raw) <= EXPECTED_MAX else None
    except (zipfile.BadZipFile, OSError, RuntimeError, ValueError, EOFError, ValidationError):
        return None
    return (meta.params.model_dump(exclude_none=True), sorted(meta.expected_rule_ids)) if meta else None


def _from_zip(zip_name: str, data: bytes) -> list[Entry]:
    limit = config.MAX_UPLOAD_KB * 1024
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
        infos = archive.infolist()
    except (zipfile.BadZipFile, OSError, ValueError):
        return [Entry(zip_name, error="Not a readable .zip file.")]
    by_name = {info.filename: info for info in infos}
    entries = []
    for info in infos:
        path = PurePosixPath(info.filename)
        if info.is_dir() or not _is_xml(path.name) or "__MACOSX" in path.parts:
            continue
        name = f"{zip_name}/{info.filename}"
        if info.file_size > limit:
            entries.append(Entry(name, error=_too_large()))
            continue
        try:
            with archive.open(info) as member:
                content = member.read(limit + 1)           # never more, whatever the header says
        except (zipfile.BadZipFile, OSError, RuntimeError, ValueError, EOFError):
            entries.append(Entry(name, error="Could not be read from the .zip."))
            continue
        if len(content) > limit:
            entries.append(Entry(name, error=_too_large()))
            continue
        stem = info.filename[:-len(path.suffix)]
        try:
            meta = _expected(archive, by_name.get(stem + ".expected.json"))
        except KeyError:
            entries.append(Entry(name, content))
            continue
        entries.append(Entry(name, content, params=meta[0], expected=meta[1]) if meta
                       else Entry(name, error=BAD_EXPECTED))
    return entries


def expand(items: list[dict]) -> list[Entry]:
    """The uploaded files, with the `.xml` entries of each `.zip` in its place. Other files are listed as skipped."""
    limit = config.MAX_UPLOAD_KB * 1024
    entries: list[Entry] = []
    for item in items:
        name = str(item.get("name") or "unnamed")
        try:
            data = base64.b64decode(str(item.get("data") or ""), validate=True)
        except (binascii.Error, ValueError):
            entries.append(Entry(name, error="Not valid base64."))
            continue
        if name.lower().endswith(".zip"):
            entries.extend(_from_zip(name, data))
        elif not _is_xml(name):
            entries.append(Entry(name, error=SKIPPED))
        elif len(data) > limit:
            entries.append(Entry(name, error=_too_large()))
        else:
            entries.append(Entry(name, data))
        if len(entries) > config.MAX_BATCH_FILES:
            raise BatchError(f"A batch holds at most {config.MAX_BATCH_FILES} invoices.")
    return entries


def _row(entry: Entry, params: dict, expected: list[str] | None = None) -> BatchFile:
    if entry.data is None:
        return BatchFile(name=entry.name, valid=None, readable=False, rule_ids=[], error=entry.error)
    report = validate(entry.data, **params)
    rule_ids = [f.rule_id for f in report.findings]
    return BatchFile(name=entry.name, valid=report.valid, readable="XML-00" not in rule_ids, rule_ids=rule_ids,
                     report=report, expected=expected,
                     matches_expected=None if expected is None else sorted(rule_ids) == sorted(expected))


def _summarise(rows: list[BatchFile]) -> BatchReport:
    rules: dict[str, int] = {}
    for row in rows:
        for rule_id in sorted(set(row.rule_ids)):
            rules[rule_id] = rules.get(rule_id, 0) + 1
    with_expected = [r for r in rows if r.expected is not None]
    summary = BatchSummary(
        files=len(rows),
        valid=sum(r.valid is True for r in rows),
        not_valid=sum(r.valid is False and r.readable for r in rows),
        unreadable=sum(r.report is not None and not r.readable for r in rows),
        skipped=sum(r.report is None for r in rows),
        rules=dict(sorted(rules.items())),
        with_expected=len(with_expected),
        matches_expected=sum(bool(r.matches_expected) for r in with_expected) if with_expected else None)
    return BatchReport(summary=summary, files=rows, rule_set_version=rule_set_version())


def validate_batch(entries: list[Entry], params: dict) -> BatchReport:
    """Every entry with the same parameters (those left out are worked out from each invoice), except one that came
    with its own .expected.json."""
    return _summarise([_row(entry, params) if entry.params is None else _row(entry, entry.params, entry.expected)
                       for entry in entries])


def validate_samples() -> BatchReport:
    """All bundled samples, each with its own parameters, compared with the rule ids it expects: a demo and a check
    of the engine."""
    rows = []
    for meta_path in sorted(config.SAMPLES_DIR.glob("*.expected.json")):
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        xml_path = meta_path.with_name(meta_path.name.removesuffix(".expected.json") + ".xml")
        rows.append(_row(Entry(xml_path.name, xml_path.read_bytes()), meta.get("params", {}),
                         meta.get("expected_rule_ids", [])))
    return _summarise(rows)


CSV_COLUMNS = ["file", "verdict", "country", "transaction_type", "stage", "issue_date", "rule_date", "rule_id",
               "severity", "title", "location", "message", "fix_hint", "doc_ref", "en16931", "rule_set_version"]


def _cell(value) -> str:
    """Text as data: a cell that starts like a formula gets a leading apostrophe (CSV injection)."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def to_csv(report: BatchReport) -> str:
    """One row per finding; a file without findings (or skipped) gets one row."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(CSV_COLUMNS)
    for row in report.files:
        verdict = "skipped" if row.valid is None else "valid" if row.valid else "not valid"
        r = row.report
        base = [row.name, verdict, r and r.country, r and r.transaction_type, r and r.stage, r and r.issue_date,
                r and r.rule_date]
        findings = r.findings if r else []
        if not findings:
            empty = ["", "", "", "", row.error or "", "", "", "", r and r.rule_set_version]
            writer.writerow([_cell(v) for v in [*base, *empty]])
        for f in findings:
            writer.writerow([_cell(v) for v in [*base, f.rule_id, f.severity, f.title, f.location, f.message,
                                                 f.fix_hint, "; ".join(f.doc_ref), "; ".join(f.en16931),
                                                 r.rule_set_version]])
    return out.getvalue()
