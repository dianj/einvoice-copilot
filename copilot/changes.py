"""Change impact: what changed for a country between two dates.

Decided in code from the documents' own dates, not by a model: a version that came into force (`valid_from`), a
version that stopped applying (`valid_to`), and an obligation date a document announces (`announces`). Each change is
cited with the sentence that says it (document and section), so it can go straight into a requirement draft.

An announced date that a later amendment replaced is left out while that amendment is in force (the fact families in
`corpus/facts.yaml`: `X_original` / `X_outdated_*` against `X`), so an outdated date is never offered as a change.
"""
import re
from datetime import date

from pydantic import BaseModel

from copilot.corpus.loader import Document, corpus, load_facts

SENTENCE = re.compile(r"(?<=[.!?])\s+")
CHANGE_WORDS = re.compile(r"\b(replaces?|replaced|lowered|raised|brings? forward|amend\w*|changes?|shortens?|"
                          r"new rule|becomes mandatory)\b", re.I)
OUTDATED = re.compile(r"_(original|outdated\w*)$")


class Change(BaseModel):
    date: date
    kind: str                  # new_document | new_version | amendment | superseded | expired | obligation
    doc_id: str
    title: str
    ref: str                   # "KS-CL-01 §2"
    quote: str                 # the sentence that says it
    summary: str
    replaces: list[str] = []
    replaced_by: list[str] = []


def date_text(day: date) -> str:
    return f"{day.day} {day.strftime('%B')} {day.year}"


def sentences(doc: Document):
    for section in doc.sections:
        for sentence in SENTENCE.split(" ".join(section.text.split())):
            if sentence:
                yield section.number, sentence


def first_sentence(doc: Document, pattern: re.Pattern | None = None) -> tuple[int, str]:
    for number, sentence in sentences(doc):
        if pattern is None or pattern.search(sentence):
            return number, sentence
    return first_sentence(doc) if pattern is not None else (doc.sections[0].number, doc.title)


def replaced_obligations(docs: list[Document], day: date) -> set[tuple[str, date]]:
    """(doc, date) pairs a later fact replaced, while the document with the current value is in force on `day`."""
    facts, in_force = load_facts(), {d.doc_id for d in docs if d.valid_from <= day <= (d.valid_to or date.max)}
    out = set()
    for key, fact in facts.items():
        base = OUTDATED.sub("", key)
        if base != key and base in facts and facts[base]["doc"] in in_force and fact["value"] != facts[base]["value"]:
            out.add((fact["doc"], fact["value"]))
    return out


def changes(country: str, start: date, end: date) -> list[Change]:
    docs = [d for d in corpus() if d.country == country]
    successors = {old: [d.doc_id for d in docs if old in d.supersedes] for old in (x.doc_id for x in docs)}
    skip = replaced_obligations(docs, end)
    out: list[Change] = []

    def add(day, kind, doc, number, quote, summary, **extra):
        out.append(Change(date=day, kind=kind, doc_id=doc.doc_id, title=doc.title, ref=f"{doc.doc_id} §{number}",
                          quote=quote, summary=summary, **extra))

    for doc in docs:
        if start <= doc.valid_from <= end:
            kind = ("amendment" if doc.doc_type == "amendment" else "new_version" if doc.supersedes
                    else "new_document")
            number, quote = first_sentence(doc, CHANGE_WORDS)
            replaced = f", replacing {', '.join(doc.supersedes)}" if doc.supersedes else ""
            add(doc.valid_from, kind, doc, number, quote,
                f"{doc.title} applies from {date_text(doc.valid_from)}{replaced}.", replaces=list(doc.supersedes))
        if doc.valid_to and start <= doc.valid_to <= end:
            after = successors.get(doc.doc_id, [])
            number, quote = first_sentence(doc)
            add(doc.valid_to, "superseded" if after else "expired", doc, number, quote,
                f"{doc.title} applies up to and including {date_text(doc.valid_to)}"
                + (f"; then {', '.join(after)}." if after else "."), replaced_by=after)
        for day in doc.announces:
            if start <= day <= end and (doc.doc_id, day) not in skip:
                number, quote = first_sentence(doc, re.compile(re.escape(date_text(day))))
                add(day, "obligation", doc, number, quote, f"From {date_text(day)} ({doc.doc_id}): {quote}")
    order = {"superseded": 0, "expired": 0, "new_document": 1, "new_version": 1, "amendment": 1, "obligation": 2}
    return sorted(out, key=lambda c: (c.date, order[c.kind], c.doc_id))
