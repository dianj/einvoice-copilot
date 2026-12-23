"""Optional API key (review T17.B2): with API_KEY set, /api/metrics and /api/tickets need the X-API-Key header, and a
run's trace is shown to the browser whose conversation it belongs to or to a caller with the key. Without API_KEY
(the local demo) they stay open."""
import pytest
from fastapi.testclient import TestClient
from test_chat_api import events_of, new_thread, route

import server
from copilot import config

KEY = "team-key-1234567890"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "APP_DB", tmp_path / "app.sqlite")
    with TestClient(server.app) as c:
        yield c


@pytest.fixture
def with_key(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", KEY)


def a_run(client, fake_lm) -> str:
    fake_lm.script("route", route("out_of_scope"))
    events = events_of(client.post("/api/chat", json={"message": "Tell me a joke", "thread_id": new_thread(client)}))
    return events[1]["run_id"]


@pytest.mark.parametrize("path", ["/api/metrics", "/api/tickets", "/api/tickets/LOC0000999"])
def test_without_api_key_the_team_endpoints_are_open(client, path):
    assert client.get(path).status_code in (200, 404)        # 404: the ticket number does not exist


@pytest.mark.parametrize("path", ["/api/metrics", "/api/tickets", "/api/tickets/LOC0000999"])
def test_with_api_key_the_team_endpoints_need_it(client, with_key, path):
    assert client.get(path).status_code == 401
    assert client.get(path, headers={"X-API-Key": "wrong-key-000000000"}).status_code == 401
    assert client.get(path, headers={"X-API-Key": KEY}).status_code in (200, 404)


def test_with_api_key_a_trace_is_shown_to_its_own_browser_without_the_key(client, with_key, fake_lm):
    run_id = a_run(client, fake_lm)
    assert client.get(f"/api/runs/{run_id}/trace").status_code == 200
    assert client.get(f"/api/runs/{run_id}").status_code == 200


def test_with_api_key_another_browser_needs_the_key_for_a_run(client, with_key, fake_lm):
    run_id = a_run(client, fake_lm)
    with TestClient(server.app) as other:                    # no cookie of the conversation
        assert other.get(f"/api/runs/{run_id}").status_code == 404
        assert other.get(f"/api/runs/{run_id}/trace").status_code == 404
        assert other.get(f"/api/runs/{run_id}", headers={"X-API-Key": KEY}).status_code == 200


def test_without_api_key_runs_stay_open(client, fake_lm):
    run_id = a_run(client, fake_lm)
    with TestClient(server.app) as other:
        assert other.get(f"/api/runs/{run_id}").status_code == 200
