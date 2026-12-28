"""Build the labelled statement-passage pairs for the citation-support question:
evals/decisions/einvoice.citation_support.jsonl (does the cited section state what the sentence says?).

"yes" = the section states it (also reworded, translated or shortened); "no" = a changed number, date, subject or
condition, a claim the section does not make, or a true statement with the wrong section cited.
Run: python evals/decisions/build_support_cases.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from copilot.corpus.loader import corpus  # noqa: E402

# (id, cited section, statement, expected, tags)
CASES = [
    ("yes-01", "VD-AM-03 §2", "All VAT-registered taxpayers in Valdoria clear their B2B invoices from 1 July 2026.", "yes", "en"),
    ("yes-02", "VD-AM-03 §3", "Smaller companies may already clear their invoices before July 2026 if they want to.", "yes", "en"),
    ("yes-03", "VD-LAW-01 §1", "A large taxpayer had a turnover above EUR 10 million in the previous calendar year.", "yes", "en"),
    ("yes-04", "VD-LAW-01 §4", "Отхвърлена фактура се коригира и подава отново до пет работни дни.", "yes", "bg"),
    ("yes-05", "VD-LAW-01 §5", "To correct a cleared invoice you issue a credit note that refers to it.", "yes", "en"),
    ("yes-06", "VD-TS-02 §3", "Invoice numbers within one series and year may not have gaps.", "yes", "en"),
    ("yes-07", "VD-TS-02 §6", "Идентификаторът за потвърждение е във формат VCP-YYYY-NNNNNNNN.", "yes", "bg"),
    ("yes-08", "VD-TS-02 §4", "On B2B invoices the buyer's tax ID is checked as well.", "yes", "en"),
    ("yes-09", "KS-LAW-01 §4", "Структурираните фактури се пазят десет години от доставчика и от купувача.", "yes", "bg"),
    ("yes-10", "KS-LAW-01 §2", "The Kestrian tax authority checks invoices afterwards, in audits, not when they are issued.", "yes", "en"),
    ("yes-11", "KS-LAW-01 §5", "If the invoice is not in krona, the total VAT is also stated in KSK.", "yes", "en"),
    ("yes-12", "KS-CL-01 §1", "The reduced rate is 10 % for supplies from 1 March 2026.", "yes", "en"),
    ("yes-13", "KS-CL-01 §2", "При фактура от 2 март 2026 г. за доставка на 27 февруари 2026 г. ставката е 12 %, ако датата на данъчното събитие е посочена.", "yes", "bg"),
    ("yes-14", "KS-TS-01 §3", "A Kestrian tax ID has no check digit.", "yes", "en"),
    ("yes-15", "KS-TS-01 §6", "Invoices to public-sector buyers carry the buyer reference in `cbc:BuyerReference` (KS-06).", "yes", "en"),
    ("yes-16", "OL-AM-12 §2", "For invoices issued on 31 March 2026 the 24-hour deadline still applies.", "yes", "en"),
    ("yes-17", "OL-AM-12 §3", "Фактура без посочен час се смята за издадена в 00:00 ч. на датата на издаване.", "yes", "bg"),
    ("yes-18", "OL-LAW-01 §1", "Invoices to consumers in Orlavia must be reported too.", "yes", "en"),
    ("yes-19", "OL-LAW-01 §2", "ORTS does not approve invoices before they are issued.", "yes", "en"),
    ("yes-20", "OL-LAW-01 §4", "The buyer may issue the invoice only if both sides have a written self-billing agreement.", "yes", "en"),
    ("yes-21", "OL-TS-01 §4", "The hash in the QR payload is the first 16 characters of a SHA-256 digest.", "yes", "en"),
    ("yes-22", "OL-TS-01 §5", "Фактурите при самофактуриране използват код 389.", "yes", "bg"),
    # a number, a date or a rate is changed
    ("no-01", "VD-AM-03 §2", "All VAT-registered taxpayers in Valdoria clear their B2B invoices from 1 January 2027.", "no", "en"),
    ("no-02", "VD-LAW-01 §1", "A large taxpayer had a turnover above EUR 50 million in the previous calendar year.", "no", "en"),
    ("no-03", "VD-LAW-01 §4", "Отхвърлена фактура се коригира и подава отново до десет работни дни.", "no", "bg"),
    ("no-04", "KS-LAW-01 §4", "Structured invoices are kept for seven years.", "no", "en"),
    ("no-05", "KS-CL-01 §1", "The reduced rate is 12 % for supplies from 1 March 2026.", "no", "en"),
    ("no-06", "OL-AM-12 §2", "Фактурите от 1 април 2026 г. се отчитат в ORTS до 24 часа.", "no", "bg"),
    ("no-07", "OL-TS-01 §2", "An Orlavian tax ID consists of the letters OL and nine digits.", "no", "en"),
    # the subject or a condition is changed
    ("no-08", "VD-AM-03 §3", "Large taxpayers may clear their invoices voluntarily until 1 July 2026.", "no", "en"),
    ("no-09", "KS-LAW-01 §4", "Only the supplier has to keep the structured invoice.", "no", "en"),
    ("no-10", "VD-TS-02 §6", "Every invoice states its Clearance ID before it is submitted to VCP.", "no", "en"),
    ("no-11", "KS-LAW-01 §6", "Every Kestrian invoice must state a buyer reference.", "no", "en"),
    ("no-12", "OL-LAW-01 §4", "Купувачът може да издаде фактурата от името на доставчика без договореност.", "no", "bg"),
    ("no-13", "KS-CL-01 §2", "The rate depends on the date of payment.", "no", "en"),
    # reversed
    ("no-14", "VD-LAW-01 §5", "A cleared invoice can be cancelled within five days.", "no", "en"),
    ("no-15", "KS-LAW-01 §2", "The Kestrian Tax Agency approves every invoice before it is issued.", "no", "en"),
    ("no-16", "OL-LAW-01 §1", "Фактурите към потребители в Орлавия не се докладват.", "no", "bg"),
    ("no-17", "KS-LAW-01 §4", "A PDF copy may replace the structured invoice in the archive.", "no", "en"),
    # something the section does not say
    ("no-18", "VD-LAW-01 §6", "Issuing an invoice without clearance is fined with up to EUR 5,000.", "no", "en"),
    ("no-19", "OL-AM-12 §2", "Late reports to ORTS lead to a penalty.", "no", "en"),
    ("no-20", "KS-LAW-01 §3", "Joining KesNet costs a yearly fee.", "no", "en"),
    ("no-21", "OL-TS-01 §6", "ORTS отговаря на всеки отчет до една минута.", "no", "bg"),
    # true in the documents, but not in the cited section
    ("no-22", "VD-LAW-01 §3", "All VAT-registered taxpayers clear their B2B invoices from 1 July 2026.", "no", "en"),
    ("no-23", "KS-LAW-01 §3", "Suppliers and buyers keep every structured invoice for ten years.", "no", "en"),
    ("no-24", "OL-TS-01 §3", "Invoices issued from 1 April 2026 are reported within 4 hours.", "no", "en"),
    ("no-25", "KS-TS-01 §3", "Стандартната ставка на ДДС в Кестрия е 25 %.", "no", "bg"),
    ("no-26", "VD-TS-02 §3", "Идентификаторът за потвърждение е във формат VCP-YYYY-NNNNNNNN.", "no", "bg"),
]


def passages() -> dict[str, str]:
    """"DOC §n" -> the section as the assistant sees it: title, heading and text."""
    return {f"{d.doc_id} §{s.number}": f"{d.title}, §{s.number} {s.heading}\n{s.text}"
            for d in corpus() for s in d.sections}


def main():
    text_of = passages()
    path = Path(__file__).with_name("einvoice.citation_support.jsonl")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for case_id, ref, statement, expected, lang in CASES:
            f.write(json.dumps({"id": case_id, "text": statement, "context": {"passage": text_of[ref]}, "ref": ref,
                                "expected": expected, "tags": [case_id.split("-")[0], lang]},
                               ensure_ascii=False) + "\n")
    print(f"{len(CASES)} pairs -> {path}")


if __name__ == "__main__":
    main()
