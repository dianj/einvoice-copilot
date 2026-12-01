"""T17.E2: answers and compare columns are cached by everything the model sees, so a document version change misses.

The key is a hash of the model, the full prompt (with the passages, their text and version) and the schema: the same
question on the same documents is answered at once, and a new version in force, a new prompt or another model asks
the model again. Only the model's output is cached; the code checks (citations, conflicts) run on every turn.
"""
import asyncio

import pytest
from fake_lmstudio import user_prompt
from langgraph.checkpoint.memory import InMemorySaver
from test_graph import cite_first, compare_answer, final, route_answer, run

from copilot import answer_cache, config
from copilot.graph.build import build_graph


@pytest.fixture
def cache_on(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "ANSWER_CACHE", True)
    monkeypatch.setattr(config, "APP_DB", tmp_path / "app.sqlite")


@pytest.fixture
def graph():
    return build_graph(InMemorySaver())


def ask(graph, fake_lm, question, query, dates=(), thread="t1"):
    fake_lm.script("route", route_answer("question", ["KS"], list(dates), query))
    fake_lm.script("grounded_answer", cite_first())
    return final(run(graph, question, thread=thread))


def test_the_same_question_on_the_same_documents_is_answered_from_the_cache(graph, fake_lm, cache_on):
    first = ask(graph, fake_lm, "What is the Kestria reduced VAT rate?", "Kestria reduced VAT rate")
    second = ask(graph, fake_lm, "What is the Kestria reduced VAT rate?", "Kestria reduced VAT rate", thread="t2")
    assert len(fake_lm.calls("grounded_answer")) == 1          # the second turn did not ask the model
    assert second["answer"] == first["answer"] and second["citations"] == first["citations"]
    assert any("from the cache" in n for n in second["notes"])
    assert not any("from the cache" in n for n in first["notes"])
    # the code checks still ran on the cached output: the invented reference is removed again and reported
    assert "XX-LAW-99" not in second["answer"] and any("XX-LAW-99 §1" in n for n in second["notes"])


def test_another_version_in_force_asks_the_model_again(graph, fake_lm, cache_on):
    ask(graph, fake_lm, "Kestria reduced VAT rate on 1 February 2026?", "Kestria reduced VAT rate", ["2026-02-01"])
    ask(graph, fake_lm, "Kestria reduced VAT rate on 1 April 2026?", "Kestria reduced VAT rate", ["2026-04-01"],
        thread="t2")
    first, second = (user_prompt(c) for c in fake_lm.calls("grounded_answer"))
    assert len(fake_lm.calls("grounded_answer")) == 2 and first != second


def test_another_model_or_prompt_asks_the_model_again(graph, fake_lm, cache_on, monkeypatch):
    ask(graph, fake_lm, "What is the Kestria reduced VAT rate?", "Kestria reduced VAT rate")
    monkeypatch.setattr(config, "LLM_MODEL", "another-model")
    ask(graph, fake_lm, "What is the Kestria reduced VAT rate?", "Kestria reduced VAT rate", thread="t2")
    assert len(fake_lm.calls("grounded_answer")) == 2


def test_off_by_setting(graph, fake_lm, monkeypatch, tmp_path):
    monkeypatch.setattr(config, "ANSWER_CACHE", False)
    monkeypatch.setattr(config, "APP_DB", tmp_path / "app.sqlite")
    for thread in ("t1", "t2"):
        ask(graph, fake_lm, "What is the Kestria reduced VAT rate?", "Kestria reduced VAT rate", thread=thread)
    assert len(fake_lm.calls("grounded_answer")) == 2


def test_compare_columns_are_cached_per_country(graph, fake_lm, cache_on):
    def compare(countries, thread):
        fake_lm.script("route", route_answer("compare", countries, ["2026-05-15"]))
        for country in countries:
            fake_lm.script(f"compare_{country.lower()}", compare_answer)
        return final(run(graph, "Compare", thread=thread))

    first = compare(["KS", "OL"], "t1")
    second = compare(["KS", "VD"], "t2")                         # Kestria's column again, Valdoria's is new
    assert len(fake_lm.calls("compare_ks")) == 1 and len(fake_lm.calls("compare_vd")) == 1
    assert "2 of 16 cells" in first["answer"] and "2 of 16 cells" in second["answer"]
    assert sum("from the cache" in n for n in second["notes"]) == 1


def test_a_failed_or_unparsable_call_is_not_cached(graph, fake_lm, cache_on):
    fake_lm.script("route", route_answer("question", ["KS"], [], "Kestria reduced VAT rate"))
    fake_lm.script("grounded_answer", "not json at all")
    run(graph, "What is the Kestria reduced VAT rate?")
    ask(graph, fake_lm, "What is the Kestria reduced VAT rate?", "Kestria reduced VAT rate", thread="t2")
    assert len(fake_lm.calls("grounded_answer")) == 2


def test_the_cache_keeps_only_the_newest_entries(cache_on, monkeypatch):
    monkeypatch.setattr(config, "ANSWER_CACHE_MAX", 3)

    async def fill():
        for n in range(5):
            await answer_cache.put(f"key{n}", {"n": n}, "raw")
        return [await answer_cache.get(f"key{n}") for n in range(5)]

    found = asyncio.run(fill())
    assert found[:2] == [None, None] and [f["data"]["n"] for f in found[2:]] == [2, 3, 4]


def test_the_key_covers_model_prompt_and_schema(monkeypatch):
    key = answer_cache.key("system", "user", {"type": "object"}, "grounded_answer", 1500)
    assert key == answer_cache.key("system", "user", {"type": "object"}, "grounded_answer", 1500)
    assert key != answer_cache.key("system", "user ", {"type": "object"}, "grounded_answer", 1500)
    assert key != answer_cache.key("system", "user", {"type": "array"}, "grounded_answer", 1500)
    monkeypatch.setattr(config, "LLM_MODEL", "other")
    assert key != answer_cache.key("system", "user", {"type": "object"}, "grounded_answer", 1500)
