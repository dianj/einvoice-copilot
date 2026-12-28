"""Runs and spans: one run per request, one span per node with tokens and documents, the trace
and the metrics over HTTP."""
import pytest
from fastapi.testclient import TestClient
from test_chat_api import events_of, new_thread, route, scripted_draft

import server
from copilot import config, observability


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "APP_DB", tmp_path / "app.sqlite")      # metrics count only this test's runs
    with TestClient(server.app) as c:
        yield c


def chat(client, **body):
    return events_of(client.post("/api/chat", json=body))


def test_a_run_is_stored_with_a_span_per_node(client, fake_lm):
    fake_lm.script("route", route("out_of_scope"))
    events = chat(client, message="Tell me a joke")
    run_id = events[1]["run_id"]
    trace = client.get(f"/api/runs/{run_id}/trace").json()
    assert trace["status"] == "ok" and [s["node"] for s in trace["spans"]] == ["route", "out_of_scope"]
    route_span = trace["spans"][0]
    assert (route_span["tokens_in"], route_span["tokens_out"], route_span["llm_calls"]) == (100, 20, 1)
    assert trace["spans"][1]["llm_calls"] == 0 and trace["spans"][1]["tokens_in"] is None
    run = client.get(f"/api/runs/{run_id}").json()
    assert run["intent"] == "out_of_scope" and run["final"]["answer"] == events[-1]["answer"]
    assert run["model"] == config.LLM_MODEL and run["ms"] >= sum(s["ms"] for s in trace["spans"])
    assert client.get("/api/runs/" + "0" * 32).status_code == 404
    assert client.get("/api/runs/not-a-run").status_code == 422


def test_retrieved_documents_and_abstention_are_recorded(client, fake_lm):
    fake_lm.script("route", route("question", ["KS"]))
    fake_lm.script("grounded_answer", {"in_documents": False, "answer": ""})
    events = chat(client, message="What is the corporate income tax rate in Kestria?")
    run = client.get(f"/api/runs/{events[1]['run_id']}").json()
    retrieve = next(s for s in run["spans"] if s["node"] == "retrieve")
    assert retrieve["doc_ids"] and all(d.startswith(("KS-", "COM-")) for d in retrieve["doc_ids"])
    assert run["abstained"] == (0 if events[-1]["citations"] else 1)


def test_the_approval_flow_is_two_runs_and_the_metrics_add_up(client, fake_lm):
    fake_lm.script("route", route("draft_requirement", ["OL"], ["1 April 2026"]))
    fake_lm.script("requirement_draft", scripted_draft)
    thread_id = new_thread(client)
    chat(client, message="Draft a requirement for the Orlavia deadline", thread_id=thread_id)
    events = chat(client, message="Create ticket", thread_id=thread_id, action="create_ticket")
    waiting = next(e for e in events if e["event"] == "approval")
    assert client.get(f"/api/runs/{events[1]['run_id']}").json()["status"] == "waiting"
    events = events_of(client.post(f"/api/threads/{thread_id}/approval",
                                   json={"interrupt_id": waiting["interrupt_id"], "approved": True}))
    run = client.get(f"/api/runs/{events[1]['run_id']}").json()
    assert run["kind"] == "approval" and run["approved"] == 1 and run["ticket"].startswith("LOCREQ")
    assert [s["node"] for s in run["spans"]] == ["approval", "create_ticket"]

    m = client.get("/api/metrics").json()
    assert m["runs"] == 3 and m["runs_per_intent"]["create_ticket"] == 2
    assert m["tickets_created"] == 1 and m["approvals"] == {"approved": 1, "rejected": 0}
    assert m["failed_runs"] == 0 and m["node_errors"] == 0
    assert set(m["latency_ms"]["nodes"]) >= {"route", "retrieve", "draft_requirement", "approval", "create_ticket"}
    assert m["latency_ms"]["end_to_end"]["n"] == 3 and m["tokens"]["in"] >= 200


def test_an_llm_outage_marks_the_run_failed(client):
    events = chat(client, message="How long are invoices archived in Kestria?")   # LM Studio is not reachable
    assert events[-1]["event"] == "error"
    run = client.get(f"/api/runs/{events[1]['run_id']}").json()
    assert run["status"] == "failed" and run["spans"][0]["status"] == "error"
    assert client.get("/api/metrics").json()["node_errors"] == 1


def test_percentiles_and_an_empty_store():
    assert observability.percentile([], 50) is None
    assert observability.percentile([10, 20, 30, 40], 50) == 20 and observability.percentile([10, 20, 30, 40], 95) == 40


# --- decision gates on the trace (review T15.7a) -----------------------------------------------------------------

@pytest.fixture
def gates(monkeypatch, tmp_path):
    """Both gates on; the route check gets no usable answer (503), the approval questions get queued answers."""
    import httpx
    from test_approval_gate import GateModel

    from copilot import decisions
    from copilot.decide import Calibration, Decider

    monkeypatch.setattr(config, "DECISION_GATE", True)
    for question in (decisions.APPROVE_TICKET, decisions.INSTRUCTION, decisions.ROUTE):
        Calibration(question.id, config.LLM_MODEL, question.prompt_hash(), 1.0, 40, "2026-11-24", {}, {}
                    ).save(tmp_path / "cal")
    model = GateModel()
    monkeypatch.setattr(decisions, "decider", lambda: Decider(
        config.LLM_BASE_URL, config.LLM_MODEL, calibration_dir=tmp_path / "cal",
        transport=httpx.MockTransport(model.handle)))
    return model


def test_the_route_check_is_on_the_route_span(client, fake_lm, gates):
    fake_lm.script("route", route("out_of_scope"))
    events = chat(client, message="Tell me a joke")
    route_span = client.get(f"/api/runs/{events[1]['run_id']}/trace").json()["spans"][0]
    assert route_span["llm_calls"] == 2                     # the router and the route check
    [gate] = route_span["gates"]
    assert gate["question"] == "einvoice.route" and gate["answer"] is None and gate["p"] is None
    assert gate["outcome"] == "kept the router's intent" and gate["ms"] >= 0
    assert client.get("/api/metrics").json()["gate_actions"] == {"einvoice.route": {gate["action"]: 1}}


def test_a_typed_approval_is_a_run_of_its_own_with_both_questions(client, fake_lm, gates):
    fake_lm.script("route", route("draft_requirement", ["OL"], ["1 April 2026"]))
    fake_lm.script("requirement_draft", scripted_draft)
    thread_id = new_thread(client)
    chat(client, message="Draft a requirement for the Orlavia deadline", thread_id=thread_id)
    chat(client, message="Create ticket", thread_id=thread_id, action="create_ticket")
    gates.answers.append({"Y": 0.8, "N": 0.2})                      # not clear enough: the card stays
    events = chat(client, message="yes I guess", thread_id=thread_id)
    assert events[-1]["awaiting_approval"] is True and events[-1]["run_id"] == events[1]["run_id"]
    run = client.get(f"/api/runs/{events[1]['run_id']}").json()
    assert run["kind"] == "approval_gate" and run["intent"] == "approval_gate" and run["status"] == "ok"
    [span] = run["spans"]
    assert span["node"] == "approval_gate" and span["llm_calls"] == 2
    assert [(g["question"], g["action"], g["outcome"]) for g in span["gates"]] == [
        ("einvoice.approve_ticket", "confirm", "asked again"),
        ("einvoice.instruction_in_reply", "confirm", "asked again")]
    assert span["gates"][0]["answer"] == "yes" and span["gates"][0]["p"] == 0.8


def test_an_older_database_gets_the_gates_column(tmp_path, monkeypatch):
    import asyncio
    import sqlite3

    path = tmp_path / "old.sqlite"
    with sqlite3.connect(path) as conn:
        conn.executescript("\n".join(line for line in observability.SCHEMA.split("\n") if "gates_json" not in line))
        assert "gates_json" not in {r[1] for r in conn.execute("PRAGMA table_info(spans)")}
    monkeypatch.setattr(config, "APP_DB", path)

    async def open_twice():
        for _ in range(2):                                   # the schema runs once per database, not per write
            db = await observability._db()
            await db.close()
    asyncio.run(open_twice())
    with sqlite3.connect(path) as conn:
        assert "gates_json" in {r[1] for r in conn.execute("PRAGMA table_info(spans)")}
    assert str(path) in observability._ready


# --- runs that never finish (review T17.A1) ---------------------------------------------------------------------

class _StuckGraph:
    """A graph that reports one node and then waits forever (a slow model), for the disconnect test."""

    async def astream(self, graph_input, config, stream_mode):
        import asyncio

        yield "updates", {"route": {"intent": "question"}}
        await asyncio.Event().wait()


def test_disconnect_marks_run_cancelled(tmp_path, monkeypatch):
    """The browser closes the stream while a node runs: the response task is cancelled. The run must not stay
    `running` forever."""
    import asyncio

    from copilot.graph.run import _stream

    monkeypatch.setattr(config, "APP_DB", tmp_path / "app.sqlite")

    async def disconnect_after_first_event():
        events, seen = [], asyncio.Event()

        async def consume():
            async for event in _stream(_StuckGraph(), "t-disconnect", {"user_input": "hi"}):
                events.append(event)
                seen.set()
        task = asyncio.create_task(consume())
        await seen.wait()
        await asyncio.sleep(0.05)              # the graph is now inside its slow node
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        return await observability.get_run(events[0]["run_id"])
    run = asyncio.run(disconnect_after_first_event())
    assert run["status"] == "cancelled" and run["ms"] is not None


def test_startup_marks_stale_runs(tmp_path, monkeypatch):
    """Runs left `running` by a crash or a restart become `interrupted` at start-up; a recent one is left alone (it may
    belong to another worker)."""
    import sqlite3
    from datetime import UTC, datetime, timedelta

    monkeypatch.setattr(config, "APP_DB", tmp_path / "app.sqlite")
    with sqlite3.connect(config.APP_DB) as conn:
        conn.executescript(observability.SCHEMA)
        for run_id, minutes in (("a" * 32, 30), ("b" * 32, 1)):
            started = (datetime.now(UTC) - timedelta(minutes=minutes)).isoformat(timespec="milliseconds")
            conn.execute("INSERT INTO runs (run_id, thread_id, kind, started_at, status, model) "
                         "VALUES (?, 't', 'message', ?, 'running', 'm')", (run_id, started))
    with TestClient(server.app) as c:
        assert c.get("/api/runs/" + "a" * 32).json()["status"] == "interrupted"
        assert c.get("/api/runs/" + "b" * 32).json()["status"] == "running"


def test_metrics_per_intent(client):
    """Review T17.D4: what a request of each kind costs in time and tokens; a failed run does not count."""
    runs = [{"run_id": run_id, "intent": intent, "ms": ms, "status": status} for run_id, intent, ms, status in (
        ("a", "question", 100, "ok"), ("b", "question", 300, "waiting"), ("c", "validate", 50, "ok"),
        ("d", "validate", 9000, "failed"))]
    spans = [{"run_id": run_id, "tokens_in": tokens_in, "tokens_out": tokens_out} for run_id, tokens_in, tokens_out in (
        ("a", 100, 10), ("a", 300, 30), ("b", 200, 60), ("c", None, None), ("d", 7000, 700))]
    assert observability.per_intent(runs, spans) == {
        "question": {"n": 2, "ms_p50": 100, "ms_p95": 300, "tokens_in_p50": 200, "tokens_out_p50": 40},
        "validate": {"n": 1, "ms_p50": 50, "ms_p95": 50, "tokens_in_p50": 0, "tokens_out_p50": 0}}
    assert client.get("/api/metrics").json()["per_intent"] == {}
