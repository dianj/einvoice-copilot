"""The EN 16931 mapping of the rules as a document (review T17.F6).

Run `python -m copilot.rules.en16931` after changing an `en16931` field in rules/*.yaml; a test checks that
docs/EN16931_MAPPING.md is up to date.
"""
from copilot import config
from copilot.rules.definitions import Rules, rules

DOC_PATH = config.BASE_DIR / "docs" / "EN16931_MAPPING.md"
ARTEFACTS = "CEN/TC 434 validation artefacts v1.3.16 (github.com/ConnectingEurope/eInvoicing-EN16931)"
KINDS = {
    "same": "checks what the EN 16931 rules check",
    "stricter": "narrows the EN 16931 rules, as a CIUS (core invoice usage specification) may",
    "differs": "allows or asks for something the EN 16931 rules forbid; a real CIUS may not do this",
    "none": "no EN 16931 rule checks this (a national or CIM-only requirement)",
}


def _cell(text: str) -> str:
    return text.replace("|", "\\|")


def mapping_document(rule_set: Rules) -> str:
    all_rules = rule_set.all
    lines = [
        "# Rules and EN 16931",
        "",
        "The countries, the Core Invoice Model (CIM) and its rules are fictional; EN 16931 is the real European",
        "standard for electronic invoices that national specifications (CIUS) build on. Each rule in `rules/*.yaml`",
        "names the EN 16931 business rules it corresponds to (`en16931` field), so the rule set can be read the way",
        "a localisation team reads a real CIUS: what is the standard, what is narrowed, what is national.",
        f"Rule ids are checked against the {ARTEFACTS} in `tests/test_en16931.py`.",
        "The mapping is by meaning, written by hand; the official Schematron is not run on the samples.",
        "",
        "Generated from the rule files by `python -m copilot.rules.en16931`; do not edit by hand.",
        "",
        "| Match | Rules | Meaning |",
        "|---|---|---|",
    ]
    for kind, meaning in KINDS.items():
        lines.append(f"| {kind} | {sum(r.en16931.match == kind for r in all_rules)} | {meaning} |")
    differs = [r for r in all_rules if r.en16931.match == "differs"]
    if differs:
        lines += ["", "## Where the fictional rules differ from EN 16931", ""]
        lines += [f"- **{r.id}** ({', '.join(r.en16931.rules)}): {r.en16931.note}" for r in differs]
    lines += ["", "## All rules", "", "| Rule | Title | Match | EN 16931 | Note |", "|---|---|---|---|---|"]
    for r in all_rules:
        lines.append(f"| {r.id} | {_cell(r.title)} | {r.en16931.match} | {', '.join(r.en16931.rules) or '–'} | "
                     f"{_cell(r.en16931.note)} |")
    return "\n".join(lines) + "\n"


def main():  # pragma: no cover  (writes the file; its content is tested through mapping_document)
    DOC_PATH.write_bytes(mapping_document(rules()).encode("utf-8"))
    print(f"Wrote {DOC_PATH}")


if __name__ == "__main__":  # pragma: no cover
    main()
