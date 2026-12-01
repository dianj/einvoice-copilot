"""T17.D3: record the model's HTTP answers once, replay them without LM Studio (CI regression without a GPU)."""
import asyncio
import json
import sys
from pathlib import Path

import httpx
import pytest
from langgraph.checkpoint.memory import InMemorySaver
from test_graph import cite_first, final, route_answer, run

from copilot import config
from copilot.graph.build import build_graph

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "evals"))

from replay import ModelTape, replay_verdict  # noqa: E402


def chat(base_url: str, body: dict) -> httpx.Response:
    return httpx.post(f"{base_url}/chat/completions", json=body, timeout=10)


BODY = {"model": "m", "temperature": 0, "messages": [{"role": "user", "content": "hi"}],
        "response_format": {"type": "json_schema", "json_schema": {"name": "route", "strict": True,
                                                                     "schema": {"type": "object"}}}}


def test_record_then_replay_without_the_model(fake_lm, tmp_path):
    fake_lm.script("route", {"intent": "question"})
    tape_file = tmp_path / "tape.json"
    with ModelTape("record", tape_file, upstream=fake_lm.base_url) as tape:
        recorded = chat(tape.base_url, BODY)
    assert recorded.status_code == 200 and len(fake_lm.requests) == 1

    with ModelTape("replay", tape_file) as tape:
        reordered = json.loads(json.dumps(BODY, sort_keys=True))     # the key does not depend on key order
        replayed = chat(tape.base_url, reordered)
        other = chat(tape.base_url, {**BODY, "temperature": 1})
    assert replayed.json() == recorded.json() and len(fake_lm.requests) == 1
    assert other.status_code == 500 and "not recorded" in other.text
    assert tape.misses == [{"name": "route", "model": "m"}]


def test_only_successful_answers_are_recorded(fake_lm, tmp_path):
    tape_file = tmp_path / "tape.json"
    with ModelTape("record", tape_file, upstream=fake_lm.base_url) as tape:
        assert chat(tape.base_url, BODY).status_code == 500           # nothing scripted: the fake answers 500
    assert json.loads(tape_file.read_text(encoding="utf-8"))["responses"] == {}


def test_the_tape_keeps_metadata_and_outcomes(fake_lm, tmp_path):
    fake_lm.script("route", {"intent": "question"})
    tape_file = tmp_path / "tape.json"
    with ModelTape("record", tape_file, upstream=fake_lm.base_url) as tape:
        chat(tape.base_url, BODY)
        tape.meta.update(model="m", outcomes={"case-1": "pass"})
    data = json.loads(tape_file.read_text(encoding="utf-8"))
    assert data["model"] == "m" and data["outcomes"] == {"case-1": "pass"} and len(data["responses"]) == 1
    with ModelTape("replay", tape_file) as tape:
        assert tape.meta["outcomes"] == {"case-1": "pass"}


def test_a_whole_graph_turn_replays_to_the_same_answer(fake_lm, tmp_path, monkeypatch):
    tape_file = tmp_path / "tape.json"

    def turn():
        return final(run(build_graph(InMemorySaver()), "What is the Kestria reduced VAT rate?"))

    fake_lm.script("route", route_answer("question", ["KS"], [], "Kestria reduced VAT rate"))
    fake_lm.script("grounded_answer", cite_first())
    with ModelTape("record", tape_file, upstream=fake_lm.base_url) as tape:
        monkeypatch.setattr(config, "LLM_BASE_URL", tape.base_url)
        live = turn()
    with ModelTape("replay", tape_file) as tape:
        monkeypatch.setattr(config, "LLM_BASE_URL", tape.base_url)
        replayed = turn()
    assert tape.misses == [] and len(fake_lm.requests) == 2           # route + answer, both only while recording
    assert replayed["answer"] == live["answer"] and replayed["citations"] == live["citations"]


def test_replay_needs_a_tape(tmp_path):
    with pytest.raises(FileNotFoundError):
        ModelTape("replay", tmp_path / "missing.json").start()


def test_models_endpoint_in_replay(tmp_path, fake_lm):
    fake_lm.script("route", {"intent": "question"})
    tape_file = tmp_path / "tape.json"
    with ModelTape("record", tape_file, upstream=fake_lm.base_url) as tape:
        chat(tape.base_url, BODY)
        tape.meta["model"] = "m"

    async def models(base_url):
        async with httpx.AsyncClient() as client:
            return (await client.get(f"{base_url}/models")).json()

    with ModelTape("replay", tape_file) as tape:
        assert asyncio.run(models(tape.base_url)) == {"object": "list", "data": [{"id": "m", "object": "model"}]}


def test_replay_verdict_fails_on_a_miss_or_a_lost_pass(tmp_path, capsys):
    tape = ModelTape("replay", tmp_path / "unused.json")
    recorded = {"a": "pass", "b": "fail", "c": "pass"}
    assert replay_verdict(tape, recorded, [{"case": "a", "outcome": "pass"}, {"case": "b", "outcome": "pass"},
                                                     {"case": "c", "outcome": "pass"}]) == 0
    assert "now passing: ['b']" in capsys.readouterr().out
    assert replay_verdict(tape, recorded, [{"case": "a", "outcome": "fail"}, {"case": "b", "outcome": "fail"},
                                                     {"case": "c", "outcome": "pass"}]) == 1
    tape.misses.append({"name": "route", "model": "m"})
    assert replay_verdict(tape, recorded, [{"case": "a", "outcome": "pass"}, {"case": "c", "outcome": "pass"}]) == 1
