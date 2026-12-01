"""Change impact: what changed for a country between two dates, decided in code from the documents' dates and cited
with the sentence that says it."""
from datetime import date

import pytest
from fastapi.testclient import TestClient

import server
from copilot.changes import changes


@pytest.fixture
def client():
    return TestClient(server.app)


def kinds(items):
    return [(c.date.isoformat(), c.kind, c.doc_id) for c in items]


def test_kestria_first_half_of_2026():
    items = changes("KS", date(2026, 1, 1), date(2026, 6, 30))
    assert kinds(items) == [
        ("2026-01-14", "superseded", "KS-CL-00"),
        ("2026-01-15", "new_version", "KS-CL-01"),
        ("2026-03-01", "obligation", "KS-CL-01"),
    ]
    rate = items[-1]
    assert rate.ref.startswith("KS-CL-01 §") and "1 March 2026" in rate.quote and "10 %" in rate.quote
    assert items[1].replaces == ["KS-CL-00"] and items[0].replaced_by == ["KS-CL-01"]


def test_valdoria_2026_shows_the_amendment_and_both_obligation_dates():
    items = changes("VD", date(2026, 1, 1), date(2026, 12, 31))
    assert ("2026-03-10", "amendment", "VD-AM-03") in kinds(items)
    assert ("2026-07-01", "obligation", "VD-AM-03") in kinds(items)
    assert ("2026-01-01", "obligation", "VD-TS-02") in kinds(items)      # Clearance ID mandatory (VD-09)
    # the outdated FAQ's 2027 date is outside the range and is never offered as a change
    assert all(c.doc_id != "VD-FAQ-01" for c in items)


def test_the_range_is_inclusive_and_ordered_by_date():
    items = changes("OL", date(2026, 4, 1), date(2026, 4, 1))
    assert kinds(items) == [("2026-04-01", "obligation", "OL-AM-12")]
    assert "4 hours" in items[0].quote
    assert changes("OL", date(2027, 1, 1), date(2027, 12, 31)) == []


def test_every_change_cites_a_real_section():
    from copilot.corpus.loader import corpus
    sections = {(d.doc_id, s.number) for d in corpus() for s in d.sections}
    for country in ("VD", "KS", "OL"):
        for c in changes(country, date(2024, 1, 1), date(2027, 12, 31)):
            doc, number = c.ref.split(" §")
            assert (doc, int(number)) in sections, c
            assert c.quote and c.summary


def test_api(client):
    r = client.get("/api/changes", params={"country": "KS", "from": "2026-01-01", "to": "2026-06-30"})
    assert r.status_code == 200
    body = r.json()
    assert [c["kind"] for c in body["changes"]] == ["superseded", "new_version", "obligation"]
    backwards = {"country": "KS", "from": "2026-06-30", "to": "2026-01-01"}
    assert client.get("/api/changes", params=backwards).status_code == 422
