"""T17.D2 / T25.S10: three paraphrases per development case, run with `--paraphrases`."""
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

EVALS = Path(__file__).resolve().parent.parent / "evals"
sys.path.insert(0, str(EVALS))

from paraphrases import PARAPHRASES, robustness, with_paraphrases  # noqa: E402

# Case ids and groups from the runner's source: importing it would set the eval environment in this process.
CASES = dict(re.findall(r'Case\("([^"]+)", "([^"]+)"', (EVALS / "run_evals.py").read_text(encoding="utf-8")))
DATE = re.compile(r"\b\d{1,2} (?:January|February|March|April|May|June|July|August|September|October|November|"
                  r"December) \d{4}\b")
CYRILLIC = re.compile("[а-яА-Я]")


def test_every_case_but_the_injections_has_three_paraphrases():
    assert set(PARAPHRASES) == {case for case, group in CASES.items() if group != "injection"}
    assert all(len(set(texts)) == 3 for texts in PARAPHRASES.values())


@pytest.mark.parametrize("case_id", sorted(PARAPHRASES))
def test_a_paraphrase_keeps_the_dates_and_the_language(case_id):
    source = (EVALS / "run_evals.py").read_text(encoding="utf-8")
    start = source.index(f'Case("{case_id}"')
    say, draft = re.search(r'Say\("([^"]*)"', source[start:]), source.find("DRAFT_OL", start)
    original_text = ("Draft a requirement for Orlavia's new 4-hour reporting deadline."
                     if draft != -1 and draft - start < say.start() else say.group(1))
    for text in PARAPHRASES[case_id]:
        assert text != original_text
        assert set(DATE.findall(text)) == set(DATE.findall(original_text)), text
        assert bool(CYRILLIC.search(text)) == bool(CYRILLIC.search(original_text)), text


@dataclass
class Say:
    message: str
    button: bool = False


@dataclass
class Case:
    id: str
    group: str
    steps: tuple
    what: str


def test_expansion_changes_only_the_first_message():
    case = Case("req-approve", "requirement_ticket", (Say("Draft it."), Say("Create ticket", button=True)), "x")
    expanded = with_paraphrases([case, Case("inj-xml-note", "injection", (Say("Validate this invoice."),), "y")])
    assert [c.id for c in expanded] == ["req-approve", "req-approve~p1", "req-approve~p2", "req-approve~p3",
                                        "inj-xml-note"]
    assert expanded[1].steps[0].message == PARAPHRASES["req-approve"][0]
    assert expanded[1].steps[1] == case.steps[1] and expanded[1].what == "x (paraphrase 1)"


def test_robustness_counts_cases_that_pass_in_every_phrasing():
    runs = [{"case": "a", "outcome": "pass"}, {"case": "a~p1", "outcome": "pass"},
            {"case": "b", "outcome": "pass"}, {"case": "b~p1", "outcome": "fail"},
            {"case": "c", "outcome": "fail"}]                  # c was not paraphrased: not counted
    assert robustness(runs) == (1, 2)
