"""Review T17.F6: each rule names the EN 16931 business rules it corresponds to, and how (same, stricter,
differs, none).

The ids are checked against the rule ids of the official CEN/TC 434 validation artefacts v1.3.16
(tests/en16931_rule_ids.txt).
"""
import csv
import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import server
from copilot import batch, config
from copilot.rules import en16931
from copilot.rules.definitions import En16931, Rule, load_rules
from copilot.rules.engine import validate

RULES = load_rules()
OFFICIAL_IDS = {line.strip() for line in (Path(__file__).parent / "en16931_rule_ids.txt")
                .read_text(encoding="utf-8").splitlines() if line.startswith("BR-")}


def test_the_official_id_list_is_complete():
    assert len(OFFICIAL_IDS) > 200 and {"BR-01", "BR-CO-10", "BR-Z-10", "BR-CL-23"} <= OFFICIAL_IDS


@pytest.mark.parametrize("rule_id", sorted(r.id for r in RULES.all))
def test_every_rule_names_existing_en16931_rules(rule_id):
    mapping = RULES.get(rule_id).en16931
    assert set(mapping.rules) <= OFFICIAL_IDS, set(mapping.rules) - OFFICIAL_IDS
    assert (mapping.match == "none") == (mapping.rules == [])


@pytest.mark.parametrize(("rule_id", "match", "rules"), [
    ("CORE-01", "same", ["BR-02"]),                                       # invoice number present
    ("CORE-05", "same", ["BR-06", "BR-07"]),                              # seller and buyer names
    ("CORE-09", "same", ["BR-CO-10"]),                                    # sum of line net amounts
    ("CORE-11", "same", ["BR-CO-16"]),                                    # amount due
    ("CORE-13", "stricter", ["BR-01"]),                                   # specification identifier = the CIM
    ("CORE-16", "differs", ["BR-CL-17", "BR-CL-18"]),                     # CIM also allows AA
    ("KS-08", "stricter", ["BR-E-10"]),                                   # text only, EN accepts text or code
    ("VD-04", "differs", ["BR-E-10", "BR-Z-10"]),                         # a reason on Z is forbidden in EN
    ("VD-08", "stricter", ["BR-50", "BR-61"]),                            # IBAN present and valid
    ("CORE-08", "none", []),                                              # EN has no quantity x price rule
    ("OL-03", "none", []),                                                # national QR hash
])
def test_known_mappings(rule_id, match, rules):
    mapping = RULES.get(rule_id).en16931
    assert (mapping.match, mapping.rules) == (match, rules)


def test_a_difference_from_en16931_must_say_why():
    for rule in RULES.all:
        if rule.en16931.match == "differs":
            assert len(rule.en16931.note) > 20, rule.id
    assert "AA" in RULES.get("CORE-16").en16931.note
    assert "BR-Z-10" in RULES.get("VD-04").en16931.note


def test_invalid_mappings_are_rejected():
    base = RULES.get("KS-06").model_dump(exclude={"country"})
    with pytest.raises(ValueError, match="en16931"):
        Rule(**{k: v for k, v in base.items() if k != "en16931"})
    with pytest.raises(ValueError, match="no EN 16931 rules"):
        En16931(match="same", rules=[])
    with pytest.raises(ValueError, match="match 'none'"):
        En16931(match="none", rules=["BR-02"])
    with pytest.raises(ValueError, match="note"):
        En16931(match="differs", rules=["BR-02"])
    with pytest.raises(ValueError, match="BR-"):
        En16931(match="same", rules=["CORE-01"])


def test_a_finding_carries_the_en16931_rules():
    data = (config.SAMPLES_DIR / "vd-04-zero-rate-no-reason.xml").read_bytes()
    finding = next(f for f in validate(data).findings if f.rule_id == "VD-04")
    assert finding.en16931 == ["BR-E-10", "BR-Z-10"]
    assert validate(b"not xml").findings[0].en16931 == []   # XML-00 is not a rule from the YAML


def test_the_csv_export_has_an_en16931_column():
    data = (config.SAMPLES_DIR / "core-01-missing-number.xml").read_bytes()
    report = batch.validate_batch([batch.Entry("a.xml", data)], {})
    rows = list(csv.DictReader(io.StringIO(batch.to_csv(report))))
    assert [(r["rule_id"], r["en16931"]) for r in rows] == [("CORE-01", "BR-02")]


def test_the_rules_api_lists_the_mapping():
    listed = TestClient(server.app).get("/api/rules").json()["rules"]
    assert all("en16931" in r for r in listed)
    assert next(r for r in listed if r["id"] == "CORE-01")["en16931"] == {"match": "same", "rules": ["BR-02"],
                                                                         "note": ""}


def test_the_mapping_document_is_up_to_date():
    """docs/EN16931_MAPPING.md is generated: python -m copilot.rules.en16931"""
    assert en16931.DOC_PATH.read_text(encoding="utf-8") == en16931.mapping_document(RULES)


def test_the_mapping_document_counts_each_kind():
    text = en16931.mapping_document(RULES)
    counts = {kind: sum(r.en16931.match == kind for r in RULES.all) for kind in ("same", "stricter", "differs", "none")}
    assert sum(counts.values()) == 44
    for kind, count in counts.items():
        assert f"| {kind} | {count} |" in text
