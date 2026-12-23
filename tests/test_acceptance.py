"""Acceptance-test kit (review T17.F4): for each rule id of an approved requirement, one invoice that the rule rejects
and one that it checks and accepts, picked from the generated samples and confirmed by the rule engine. The kit is
listed in the ticket and downloads as a zip that the Batch mode of Validate checks as it is."""
import base64
import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient

import server
from copilot import acceptance, batch, config
from copilot.integrations.servicenow.models import RequirementDraft
from copilot.rules.definitions import rules
from copilot.rules.engine import validate

ALL_RULES = sorted({r.id for rule_set in rules().sets.values() for r in rule_set.rules})


def own_country(rule_id: str) -> str:
    prefix = rule_id.split("-")[0]
    return {"VD": "VD", "KS": "KS", "OL": "OL"}.get(prefix, "VD")


def check(case) -> list[str]:
    """The rule engine on the case's sample, with the case's parameters: (rules checked, rule ids found)."""
    report = validate((config.SAMPLES_DIR / case.file).read_bytes(), **case.params)
    return report.rules_checked, [f.rule_id for f in report.findings]


@pytest.mark.parametrize("rule_id", ALL_RULES)
def test_every_rule_has_an_invoice_it_rejects_and_one_it_accepts(rule_id):
    kit = acceptance.build_kit([rule_id], own_country(rule_id))
    assert kit.missing == []
    fails, passes = kit.cases
    assert (fails.rule_id, fails.outcome, passes.rule_id, passes.outcome) == (rule_id, "fails", rule_id, "passes")
    checked, found = check(fails)
    assert rule_id in found and sorted(found) == fails.expected_rule_ids
    checked, found = check(passes)
    assert rule_id in checked and rule_id not in found and sorted(found) == passes.expected_rule_ids


def test_the_cleanest_samples_of_the_ticket_country_come_first():
    kit = acceptance.build_kit(["CORE-11", "OL-05"], "OL")
    by_case = {(c.rule_id, c.outcome): c for c in kit.cases}
    assert by_case[("OL-05", "fails")].expected_rule_ids == ["OL-05"]          # only that rule, when there is one
    assert by_case[("CORE-11", "passes")].file.startswith("ol-")               # a valid invoice of the country
    assert by_case[("CORE-11", "passes")].expected_rule_ids == []


def test_unknown_rule_ids_are_listed_as_missing_and_repeats_dropped():
    kit = acceptance.build_kit(["KS-05", "XX-99", "KS-05"], "KS")
    assert kit.rule_ids == ["KS-05", "XX-99"] and kit.missing == ["XX-99"]
    assert [c.rule_id for c in kit.cases] == ["KS-05", "KS-05"]


def test_a_kit_without_rule_ids_is_empty():
    kit = acceptance.build_kit([], "VD")
    assert kit.cases == [] and kit.missing == [] and acceptance.ticket_text(kit) == ""


def test_the_zip_holds_each_invoice_once_with_its_expected_findings():
    kit = acceptance.build_kit(["KS-05", "KS-01"], "KS")
    archive = zipfile.ZipFile(io.BytesIO(acceptance.kit_zip(kit)))
    names = archive.namelist()
    files = sorted({c.file for c in kit.cases})
    assert sorted(n for n in names if n.endswith(".xml")) == files
    assert "README.txt" in names and len(names) == 2 * len(files) + 1
    for case in kit.cases:
        meta = json.loads(archive.read(case.file.removesuffix(".xml") + ".expected.json"))
        assert meta["params"] == case.params and meta["expected_rule_ids"] == case.expected_rule_ids
    readme = archive.read("README.txt").decode()
    assert "KS-05" in readme and kit.rule_set_version in readme


def test_the_kit_zip_passes_the_batch_check_as_it_is():
    kit = acceptance.build_kit(["OL-05", "CORE-11", "VD-06"], "OL")
    data = base64.b64encode(acceptance.kit_zip(kit)).decode()
    report = batch.validate_batch(batch.expand([{"name": "kit.zip", "data": data}]), {"country": "VD"})
    assert report.summary.files == len({c.file for c in kit.cases})
    assert report.summary.with_expected == report.summary.files
    assert report.summary.matches_expected == report.summary.files     # own params beat the ones on the left


def test_the_ticket_text_names_both_invoices_per_rule():
    kit = acceptance.build_kit(["OL-05", "XX-99"], "OL")
    text = acceptance.ticket_text(kit)
    fails, passes = kit.cases
    assert text.startswith("Acceptance tests")
    assert f"OL-05: {fails.file} is rejected with OL-05; {passes.file} passes OL-05." in text
    assert "XX-99: no sample yet" in text


def test_the_ticket_story_gets_the_list_and_stays_within_its_limit():
    draft = {"title": "Orlavia deadline", "country": "OL", "user_story": "As an analyst, I want it.",
             "acceptance_criteria": ["Reported within 4 hours."], "rule_ids": ["OL-05"],
             "doc_refs": ["OL-AM-12"], "priority": "high", "as_of": "2026-04-01"}
    story = acceptance.with_kit(draft)["user_story"]
    assert story.startswith("As an analyst, I want it.\n\nAcceptance tests") and "OL-05" in story
    shorter = acceptance.with_kit({**draft, "user_story": "x" * 3900})["user_story"]
    assert shorter.endswith("\n\nAcceptance tests: download the kit from this ticket in E-Invoice Copilot.")
    long = acceptance.with_kit({**draft, "user_story": "x" * 3990})["user_story"]
    assert len(long) <= 4000 and long.startswith("x" * 3990)
    RequirementDraft.model_validate(acceptance.with_kit({**draft, "user_story": "x" * 3990}))
    assert acceptance.with_kit({**draft, "rule_ids": []}) == {**draft, "rule_ids": []}


# --- a zip with .expected.json files in Batch ----------------------------------------------------------------------

def zipped(entries: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    return buffer.getvalue()


def upload(entries: dict[str, bytes]) -> list[dict]:
    return [{"name": "pack.zip", "data": base64.b64encode(zipped(entries)).decode()}]


B2G = (config.SAMPLES_DIR / "ks-06-b2g-no-buyer-reference.xml").read_bytes()
B2G_META = (config.SAMPLES_DIR / "ks-06-b2g-no-buyer-reference.expected.json").read_bytes()


def test_an_expected_json_next_to_an_invoice_sets_its_parameters_and_expected_findings():
    entries = batch.expand(upload({"a/ks06.xml": B2G, "a/ks06.expected.json": B2G_META, "plain.xml": B2G}))
    assert [e.name for e in entries] == ["pack.zip/a/ks06.xml", "pack.zip/plain.xml"]
    meta = json.loads(B2G_META)
    assert entries[0].params == meta["params"] and entries[0].expected == meta["expected_rule_ids"]
    assert entries[1].params is None and entries[1].expected is None
    report = batch.validate_batch(entries, {})
    assert report.files[0].matches_expected is True and report.files[1].matches_expected is None
    assert report.summary.with_expected == 1 and report.summary.matches_expected == 1


@pytest.mark.parametrize("meta", [b"{not json", b'{"params": {"country": "XX"}}', b'{"params": [], "x": 1}',
                                  b'{"params": {"colour": "red"}}', b'{"expected_rule_ids": "KS-06"}'])
def test_a_broken_expected_json_skips_its_invoice(meta):
    entries = batch.expand(upload({"ks06.xml": B2G, "ks06.expected.json": meta}))
    assert entries[0].data is None and entries[0].error == "Its .expected.json is not valid: skipped."


def test_an_oversized_expected_json_is_not_read(monkeypatch):
    entries = batch.expand(upload({"ks06.xml": B2G, "ks06.expected.json": b'{"params": {}}' + b" " * 70000}))
    assert entries[0].data is None and entries[0].error == "Its .expected.json is not valid: skipped."


# --- the API -------------------------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def client():
    with TestClient(server.app) as c:
        yield c


@pytest.fixture
def ticket(client):
    from copilot.integrations.servicenow import ticket_system

    draft = RequirementDraft(title="Orlavia: issue time", country="OL", user_story="As an analyst, I want it.",
                             acceptance_criteria=["Issue time is required."], rule_ids=["OL-05", "CORE-11"],
                             doc_refs=["OL-AM-12"], priority="high", as_of="2026-04-01")
    return client.portal.call(ticket_system().create_requirement, draft, "kit-test", "thread").number


def test_the_kit_of_a_ticket_as_json_and_as_a_zip(client, ticket):
    kit = client.get(f"/api/tickets/{ticket}/kit").json()
    assert kit["rule_ids"] == ["OL-05", "CORE-11"] and len(kit["cases"]) == 4 and kit["missing"] == []
    response = client.get(f"/api/tickets/{ticket}/kit?format=zip")
    assert response.status_code == 200 and response.headers["content-type"] == "application/zip"
    assert f'filename="{ticket}-acceptance-tests.zip"' in response.headers["content-disposition"]
    assert "README.txt" in zipfile.ZipFile(io.BytesIO(response.content)).namelist()


def test_the_kit_of_an_unknown_ticket_is_404_and_needs_the_team_key(client, ticket, monkeypatch):
    assert client.get("/api/tickets/LOCREQ9999999/kit").status_code == 404
    assert client.get(f"/api/tickets/{ticket}/kit?format=pdf").status_code == 422
    monkeypatch.setattr(config, "API_KEY", "s3cret")
    assert client.get(f"/api/tickets/{ticket}/kit").status_code == 401
    assert client.get(f"/api/tickets/{ticket}/kit", headers={"X-API-Key": "s3cret"}).status_code == 200
