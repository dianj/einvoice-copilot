"""The citation-support measurement: how answers are cut into cited sentences, and what the report counts."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "evals"), str(ROOT / "evals" / "decisions")]

import build_support_cases  # noqa: E402
import citation_support  # noqa: E402

from copilot import decisions  # noqa: E402


def test_each_sentence_keeps_its_own_citations():
    answer = ("On 1 March 2026:\nThe rate is 10 % for supplies from 1 March 2026 [KS-CL-01 §1]. It depends on the tax "
              "point date [KS-CL-01 §2, KS-TS-01 §5].\n\nThis is an extra remark.")
    assert citation_support.sentences(answer) == [
        ("The rate is 10 % for supplies from 1 March 2026.", ["KS-CL-01 §1"]),
        ("It depends on the tax point date.", ["KS-CL-01 §2", "KS-TS-01 §5"]),
        ("This is an extra remark.", [])]


def test_bulgarian_dates_and_citations_after_the_full_stop():
    answer = ("Към 15 май 2026 г.: Срокът е 4 часа от 1 април 2026 г. за всички фактури. [OL-AM-12 §2] Важи и за "
              "кредитни известия. Започва от 1 юли 2026 г. [OL-AM-12 §1].")
    assert citation_support.sentences(answer) == [
        ("Срокът е 4 часа от 1 април 2026 г. за всички фактури.", ["OL-AM-12 §2"]),
        ("Важи и за кредитни известия.", []),
        ("Започва от 1 юли 2026 г.", ["OL-AM-12 §1"])]


def test_the_report_counts_coverage_and_support_and_lists_the_rest():
    rows = [{"answer": 1, "sentence": "A.", "refs": ["X-LAW-01 §1"], "p": 0.99},
            {"answer": 1, "sentence": "B.", "refs": ["X-LAW-01 §2"], "p": 0.2},
            {"answer": 2, "sentence": "C.", "refs": ["X-LAW-01 §3"], "p": None},
            {"answer": 2, "sentence": "D.", "refs": [], "p": None}]
    text = "\n".join(citation_support.report(rows, "m", "tape.json"))
    assert "| with a citation | 3/4 |" in text and "| cited passages support the sentence | 1/3 |" in text
    assert "- B. [X-LAW-01 §2], p = 0.20" in text and "- C. [X-LAW-01 §3], p = no answer" in text and "\n- D." in text


def test_the_tape_has_grounded_answers_with_known_sections():
    answers = citation_support.grounded_answers(ROOT / "evals" / "recordings" / "gemma.json")
    known = build_support_cases.passages()
    cited = [ref for a in answers for _, refs in citation_support.sentences(a) for ref in refs]
    assert len(answers) >= 15 and len(cited) >= 30 and set(cited) <= set(known)


def test_the_labelled_pairs_are_in_step_with_the_documents():
    path = ROOT / "evals" / "decisions" / f"{decisions.CITATION_SUPPORT.id}.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    known = build_support_cases.passages()
    assert len(rows) == len(build_support_cases.CASES) == 48
    assert all(r["context"]["passage"] == known[r["ref"]] for r in rows)
