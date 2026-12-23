"""Acceptance-test kit (review T17.F4): for each rule id of an approved requirement, one invoice that the rule rejects
and one that the rule checks and accepts. A developer who implements the requirement runs the kit; a tester re-runs it
after every change.

The invoices are the generated samples (`samples/generator.py`), each with its `.expected.json`. Every sample is run
through the rule engine once with its own parameters, so a case is picked by what the engine does, not by its file
name: "fails" = the rule fires on it; "passes" = the rule was checked on it and did not fire. Preferred: the sample of
the ticket's country with the fewest other findings (a valid invoice for "passes", only that rule for "fails").
A rule id without such a pair is listed as missing. The kit downloads as a zip of the invoices and their
`.expected.json` files, which Validate > Batch checks as it is (each file with its own parameters).
"""
import functools
import io
import json
import zipfile
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel

from copilot import config
from copilot.rules.engine import rule_set_version, validate

STORY_MAX = 4000            # RequirementDraft.user_story


class KitCase(BaseModel):
    rule_id: str
    outcome: Literal["fails", "passes"]
    file: str
    description: str
    params: dict
    expected_rule_ids: list[str]


class AcceptanceKit(BaseModel):
    rule_ids: list[str]
    cases: list[KitCase]
    missing: list[str]          # rule ids without a sample pair
    rule_set_version: str


@dataclass(frozen=True)
class Sample:
    file: str
    description: str
    params: dict
    country: str | None
    checked: frozenset
    found: tuple


@functools.lru_cache(maxsize=4)
def _samples(version: str) -> tuple[Sample, ...]:
    """Every sample, run once through the engine (cached per rule-set version)."""
    found = []
    for meta_path in sorted(config.SAMPLES_DIR.glob("*.expected.json")):
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        file = meta_path.name.removesuffix(".expected.json") + ".xml"
        params = meta.get("params", {})
        report = validate((config.SAMPLES_DIR / file).read_bytes(), **params)
        found.append(Sample(file, meta.get("description", ""), params, report.country, frozenset(report.rules_checked),
                            tuple(sorted(f.rule_id for f in report.findings))))
    return tuple(found)


def _case(rule_id: str, outcome: str, sample: Sample) -> KitCase:
    return KitCase(rule_id=rule_id, outcome=outcome, file=sample.file, description=sample.description,
                   params=sample.params, expected_rule_ids=list(sample.found))


def build_kit(rule_ids: list[str], country: str) -> AcceptanceKit:
    samples = _samples(rule_set_version())
    wanted = list(dict.fromkeys(rule_ids))
    cases, missing = [], []
    for rule_id in wanted:
        fails = [s for s in samples if rule_id in s.found]
        passes = [s for s in samples if rule_id in s.checked and rule_id not in s.found]
        if not fails or not passes:
            missing.append(rule_id)
            continue
        fail = min(fails, key=lambda s: (s.found != (rule_id,), s.country != country, len(s.found), s.file))
        ok = min(passes, key=lambda s: (bool(s.found), s.country != country, len(s.found), s.file))
        cases += [_case(rule_id, "fails", fail), _case(rule_id, "passes", ok)]
    return AcceptanceKit(rule_ids=wanted, cases=cases, missing=missing, rule_set_version=rule_set_version())


def ticket_text(kit: AcceptanceKit) -> str:
    """The kit as plain lines for the ticket (also in ServiceNow, which has no field for it)."""
    if not kit.rule_ids:
        return ""
    lines = [f"Acceptance tests (rule set {kit.rule_set_version}; invoices from the samples):"]
    by_rule = {}
    for case in kit.cases:
        by_rule.setdefault(case.rule_id, {})[case.outcome] = case.file
    for rule_id in kit.rule_ids:
        if rule_id in by_rule:
            files = by_rule[rule_id]
            lines.append(f"- {rule_id}: {files['fails']} is rejected with {rule_id}; "
                         f"{files['passes']} passes {rule_id}.")
        else:
            lines.append(f"- {rule_id}: no sample yet; write one before the change is accepted.")
    return "\n".join(lines)


def with_kit(draft: dict) -> dict:
    """The approved draft with the kit added to its user story, as it goes into the ticket. Without rule ids, or if
    the list would not fit, only what fits: a story is never cut."""
    text = ticket_text(build_kit(draft.get("rule_ids") or [], draft["country"]))
    if not text:
        return draft
    story = draft["user_story"]
    room = STORY_MAX - len(story) - 2
    if len(text) > room:
        short = "Acceptance tests: download the kit from this ticket in E-Invoice Copilot."
        if len(short) > room:
            return draft
        text = short
    return {**draft, "user_story": f"{story}\n\n{text}"}


def kit_zip(kit: AcceptanceKit) -> bytes:
    """Each invoice once, with its `.expected.json`, and a README.txt that lists the cases."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("README.txt", "\n".join([
            ticket_text(kit), "",
            "Each .xml has an .expected.json with the parameters to validate it with and the rule ids it must give.",
            "Check them all at once: E-Invoice Copilot > Validate > Batch, drop this zip.", ""]))
        for case in kit.cases:
            if case.file in archive.namelist():
                continue
            archive.writestr(case.file, (config.SAMPLES_DIR / case.file).read_bytes())
            meta = {"description": case.description, "params": case.params,
                    "expected_rule_ids": case.expected_rule_ids}
            archive.writestr(case.file.removesuffix(".xml") + ".expected.json", json.dumps(meta, indent=2) + "\n")
    return buffer.getvalue()
