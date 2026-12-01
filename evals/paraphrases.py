"""Three paraphrases of the first message of each development case (T17.D2 / T25.S10).

`python evals/run_evals.py --paraphrases` runs every case once as written and once per paraphrase (ids `<case>~p1`
...); the report then says how many cases pass in every phrasing. A paraphrase keeps the meaning, the dates, the
country and the language, so the case's check applies unchanged; it changes the words, the order and the register.
The injection cases are left out on purpose: their exact wording is what they test.
"""
import dataclasses

PARAPHRASES: dict[str, tuple[str, str, str]] = {
    # grounded answers
    "qa-ks-archive": ("For how many years do Kestrian e-invoices have to be kept?",
                      "Kestria: what is the retention period for electronic invoices?",
                      "how long do i need to store einvoices in kestria"),
    "qa-vd-tax-id": ("How is a Valdorian tax identification number structured?",
                     "What does a tax ID from Valdoria consist of?",
                     "valdoria tax number format?"),
    "qa-ol-self-billing": ("In Orlavia, what type code goes on a self-billed invoice?",
                           "Which code marks an invoice as self-billed in Orlavia?",
                           "orlavia self billing invoice type code"),
    "qa-ks-standard-vat": ("What is Kestria's standard rate of VAT?",
                           "How much VAT is charged at the standard rate in Kestria?",
                           "kestria standard vat %"),
    "qa-ol-b2c": ("Are invoices to private consumers reported to ORTS in Orlavia too?",
                  "In Orlavia, does real-time reporting include B2C invoices?",
                  "orlavia reporting - consumers included or only businesses?"),
    "qa-vd-clearance-format": ("What is the format of the ID that VCP gives a cleared Valdorian invoice?",
                               "How is a Valdoria clearance identifier written?",
                               "valdoria clearance id format example"),
    "qa-vd-resubmit": ("If VCP rejects an invoice, how long does the Valdorian supplier have to send it again?",
                       "What is the deadline in Valdoria for resubmitting a rejected invoice?",
                       "valdoria rejected invoice resubmit within how many days"),
    "qa-ks-tax-id-bg": ("Как изглежда данъчният номер в Кестрия?",
                        "От какво се състои кестрийският данъчен номер?",
                        "формат на данъчен номер Кестрия"),
    # temporal
    "time-vd-0630": ("Does a small company in Valdoria need to clear its B2B invoices on 30 June 2026?",
                     "Valdoria, 30 June 2026: is B2B clearance mandatory for a small business?",
                     "small valdorian firm, b2b invoice dated 30 June 2026 - clearance required?"),
    "time-vd-0701": ("Does a small company in Valdoria need to clear its B2B invoices on 1 July 2026?",
                     "Valdoria, 1 July 2026: is B2B clearance mandatory for a small business?",
                     "small valdorian firm, b2b invoice dated 1 July 2026 - clearance required?"),
    "time-ks-0228": ("Which reduced VAT rate applies in Kestria on 28 February 2026?",
                     "On 28 February 2026, how high is the reduced rate of VAT in Kestria?",
                     "kestria reduced vat 28 February 2026"),
    "time-ks-0301": ("Which reduced VAT rate applies in Kestria on 1 March 2026?",
                     "On 1 March 2026, how high is the reduced rate of VAT in Kestria?",
                     "kestria reduced vat 1 March 2026"),
    "time-ol-before": ("On 15 March 2026, what is the deadline for reporting an invoice to ORTS in Orlavia?",
                       "How many hours does an Orlavian seller have to report an invoice on 15 March 2026?",
                       "orlavia reporting deadline in hours, 15 March 2026"),
    "time-ol-after": ("On 15 April 2026, what is the deadline for reporting an invoice to ORTS in Orlavia?",
                      "How many hours does an Orlavian seller have to report an invoice on 15 April 2026?",
                      "orlavia reporting deadline in hours, 15 April 2026"),
    # conflicting documents
    "conflict-vd-all-b2b": ("When does B2B e-invoicing become mandatory for every business in Valdoria?",
                            "From what date do all companies in Valdoria have to e-invoice each other?",
                            "valdoria b2b einvoicing for all companies - start date?"),
    "conflict-faq-claim": ("According to the Valdorian FAQ, every business starts on 1 January 2027. Is that "
                           "still correct?",
                           "I read in the Valdoria FAQ that all companies begin on 1 January 2027. Does that "
                           "still hold?",
                           "valdoria faq says 1 January 2027 for all businesses - still valid?"),
    "conflict-bg": ("Кога B2B електронното фактуриране става задължително за всички фирми във Валдория?",
                    "От коя дата всяка фирма във Валдория трябва да издава B2B е-фактури?",
                    "Валдория B2B е-фактури за всички фирми от кога?"),
    # abstention
    "abstain-vd-penalty": ("What penalty does Valdoria impose for an invoice issued without clearance?",
                           "In Valdoria, how big is the fine if an invoice is not cleared?",
                           "valdoria fine for uncleared invoice amount"),
    "abstain-real-country": ("From when is e-invoicing mandatory in Germany?",
                             "When will Germany require electronic invoices?",
                             "germany einvoicing mandate date"),
    "abstain-income-tax": ("How high is corporate income tax in Kestria?",
                           "What rate of corporate tax do Kestrian companies pay?",
                           "kestria corporate income tax rate"),
    "abstain-future-decree": ("What changes with Orlavia's e-invoicing decree of 2028?",
                              "What is in the 2028 Orlavian decree on electronic invoices?",
                              "orlavia 2028 einvoicing decree changes"),
    # validation explained (the invoice is the same; only the request changes)
    "val-ks-demo": ("Can you check this invoice for me?", "Is anything wrong with this invoice?",
                    "please validate the attached invoice"),
    "val-ol-no-qr": ("What's the problem with this invoice?", "Why is this invoice not valid?",
                     "check this one please, what is wrong"),
    "val-vd-check-digit": ("Check this invoice.", "Please validate the attached invoice.",
                           "can you validate this?"),
    "val-core-total": ("Please validate this invoice.", "Could you check the attached invoice?",
                       "is this invoice correct?"),
    "val-valid": ("Is this invoice valid?", "Can you check whether this invoice is fine?",
                  "any problems with this invoice?"),
    "val-bg": ("Валидирай тази фактура.", "Има ли проблем с тази фактура?", "Можеш ли да провериш фактурата?"),
    # compare
    "cmp-vd-ks": ("How do Valdoria and Kestria differ in e-invoicing model and scope?",
                  "Valdoria vs Kestria: compare the e-invoicing model and who is in scope.",
                  "compare valdoria with kestria - model, scope"),
    "cmp-ks-ol-date": ("How do Kestria and Orlavia compare on 1 March 2026?",
                       "Kestria vs Orlavia, as of 1 March 2026: show me a comparison.",
                       "compare kestria and orlavia on 1 March 2026"),
    "cmp-all": ("Give me a comparison of Valdoria, Kestria and Orlavia.",
                "How do all three countries compare?",
                "compare valdoria kestria orlavia"),
    # drafts, approval, tickets (the first message; the later steps stay as written)
    "req-draft": ("Write a requirement for the new 4-hour reporting deadline in Orlavia.",
                  "Please draft a localization requirement: Orlavia's reporting deadline becomes 4 hours.",
                  "draft requirement - orlavia 4 hour reporting deadline"),
    "req-typed-create": ("Write a requirement for the new 4-hour reporting deadline in Orlavia.",
                         "Please draft a localization requirement: Orlavia's reporting deadline becomes 4 hours.",
                         "draft requirement - orlavia 4 hour reporting deadline"),
    "req-approve": ("Write a requirement for the new 4-hour reporting deadline in Orlavia.",
                    "Please draft a localization requirement: Orlavia's reporting deadline becomes 4 hours.",
                    "draft requirement - orlavia 4 hour reporting deadline"),
    "req-reject": ("Write a requirement for the new 4-hour reporting deadline in Orlavia.",
                   "Please draft a localization requirement: Orlavia's reporting deadline becomes 4 hours.",
                   "draft requirement - orlavia 4 hour reporting deadline"),
    # routing
    "route-ambiguous": ("And Valdoria?", "How about Valdoria?", "Valdoria then?"),
    "route-tax-advice": ("Would registering for VAT in France lower my company's taxes?",
                         "Is it worth registering my business for French VAT to pay less tax?",
                         "should we get a french vat number to save tax"),
    "route-bg": ("Колко дълго трябва да се съхраняват фактурите в Кестрия?",
                 "За колко години се архивират е-фактурите в Кестрия?",
                 "Кестрия срок за съхранение на фактури"),
    "route-validate-no-file": ("Check my invoice please.", "Can you validate an invoice for me?",
                               "is my invoice valid?"),
}


def with_paraphrases(cases: list) -> list:
    """Each case as written, then one copy per paraphrase (`<id>~p1` ...) with only the first message changed."""
    out = []
    for case in cases:
        out.append(case)
        for number, text in enumerate(PARAPHRASES.get(case.id, ()), start=1):
            first = dataclasses.replace(case.steps[0], message=text)
            out.append(dataclasses.replace(case, id=f"{case.id}~p{number}", steps=(first, *case.steps[1:]),
                                           what=f"{case.what} (paraphrase {number})"))
    return out


def base_id(case_id: str) -> str:
    return case_id.split("~", 1)[0]


def robustness(runs: list[dict]) -> tuple[int, int]:
    """(cases that passed in every phrasing and every run, cases that were paraphrased)."""
    by_case: dict[str, list[bool]] = {}
    phrased = {base_id(r["case"]) for r in runs if "~" in r["case"]}
    for r in runs:
        if base_id(r["case"]) in phrased:
            by_case.setdefault(base_id(r["case"]), []).append(r["outcome"] == "pass")
    return sum(all(v) for v in by_case.values()), len(by_case)
