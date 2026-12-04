"""Qwen 3.8 27B UD-Q3_K_XL (LineCare evals, 2026-12-03): with reasoning off the prompt already closes the think block,
yet the model sometimes writes a draft, a second "</think>" and then the answer; LM Studio leaves all of it in the
content. Here that lands inside a JSON string field (or, without the grammar, before the JSON): only the text after
the last "</think>" may reach the user."""
import asyncio

from fake_lmstudio import user_prompt
from langgraph.checkpoint.memory import InMemorySaver
from test_graph import REF_IN_PROMPT, final, route_answer, run

from copilot.graph.build import build_graph
from copilot.llm import parse_json, strip_reasoning

LEAKED = ("I'm sorry, but I don't have that information.\n</think>\n\n"
          "I'm sorry, I don't have that information. Is there anything else I can help you with?")
FINAL = "I'm sorry, I don't have that information. Is there anything else I can help you with?"


def test_only_the_text_after_the_last_closing_tag_is_kept():
    assert strip_reasoning(LEAKED) == FINAL
    assert strip_reasoning("<think>plan</think>Answer.</think>") == "Answer."
    assert strip_reasoning("No tag here.") == "No tag here."
    assert strip_reasoning("") == ""


def test_a_draft_before_the_json_is_dropped():
    assert parse_json('Let me answer.\n</think>\n\n{"answer": "Ten years."}') == {"answer": "Ten years."}


def test_a_leak_inside_a_json_field_is_cleaned(fake_lm):
    from copilot.llm import complete_json
    schema = {"type": "object", "properties": {"answer": {"type": "string"}}, "required": ["answer"],
              "additionalProperties": False}
    fake_lm.script("leak", {"answer": LEAKED})
    result = asyncio.run(complete_json("system", "user", schema, "leak"))
    assert result.data == {"answer": FINAL}


def test_the_user_never_sees_the_draft_or_the_tag(fake_lm):
    fake_lm.script("route", route_answer("question", ["OL"], [], "Orlavia payroll tax invoices"))
    fake_lm.script("grounded_answer", {"in_documents": False, "answer": LEAKED})
    result = final(run(build_graph(InMemorySaver()), "What payroll tax applies to Orlavian invoices?"))
    assert result["answer"] == FINAL


def test_a_cited_answer_keeps_its_citation_after_the_tag(fake_lm):
    def respond(payload):
        ref = REF_IN_PROMPT.search(user_prompt(payload)).group(1)
        return {"in_documents": True, "answer": f"Draft [{ref}].\n</think>\n\nWithin 24 hours [{ref}]."}

    fake_lm.script("route", route_answer("question", ["OL"], [], "Orlavia reporting deadline"))
    fake_lm.script("grounded_answer", respond)
    result = final(run(build_graph(InMemorySaver()), "What is the Orlavian reporting deadline?"))
    assert result["answer"].startswith("Within 24 hours [") and "think>" not in result["answer"]
    assert result["citations"]


def test_a_json_draft_before_the_json_answer_is_dropped():
    # review find: the draft itself can be JSON, so there is no tag before the first "{"
    assert parse_json('{"answer": "x"}\n</think>\n\n{"answer": "y"}') == {"answer": "y"}
