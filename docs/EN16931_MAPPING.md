# Rules and EN 16931

The countries, the Core Invoice Model (CIM) and its rules are fictional; EN 16931 is the real European
standard for electronic invoices that national specifications (CIUS) build on. Each rule in `rules/*.yaml`
names the EN 16931 business rules it corresponds to (`en16931` field), so the rule set can be read the way
a localisation team reads a real CIUS: what is the standard, what is narrowed, what is national.
Rule ids are checked against the CEN/TC 434 validation artefacts v1.3.16 (github.com/ConnectingEurope/eInvoicing-EN16931) in `tests/test_en16931.py`.
The mapping is by meaning, written by hand; the official Schematron is not run on the samples.

Generated from the rule files by `python -m copilot.rules.en16931`; do not edit by hand.

| Match | Rules | Meaning |
|---|---|---|
| same | 8 | checks what the EN 16931 rules check |
| stricter | 18 | narrows the EN 16931 rules, as a CIUS (core invoice usage specification) may |
| differs | 2 | allows or asks for something the EN 16931 rules forbid; a real CIUS may not do this |
| none | 16 | no EN 16931 rule checks this (a national or CIM-only requirement) |

## Where the fictional rules differ from EN 16931

- **CORE-16** (BR-CL-17, BR-CL-18): The CIM list also has AA (lower rate, used by Kestria); EN 16931 does not accept AA and writes a lower rate as category S with its own percentage.
- **VD-04** (BR-E-10, BR-Z-10): VD-04 asks for a reason on every 0 % subtotal; EN 16931 asks for one on exempt (E) subtotals (BR-E-10) and forbids one on zero-rated (Z) subtotals (BR-Z-10).

## All rules

| Rule | Title | Match | EN 16931 | Note |
|---|---|---|---|---|
| CORE-01 | Invoice number is present | same | BR-02 |  |
| CORE-02 | Issue date is present and a valid date | same | BR-03 |  |
| CORE-03 | Invoice type code is in the code list | stricter | BR-04, BR-CL-01 | Only 380 and 381 of UNTDID 1001; Orlavia adds 389. |
| CORE-04 | Document currency code is in the code list | stricter | BR-05, BR-CL-04 | A subset of ISO 4217 plus the fictional Kestrian krona (KSK). |
| CORE-05 | Seller and buyer names are present | same | BR-06, BR-07 |  |
| CORE-06 | Seller tax ID is present | stricter | BR-CO-26 | EN 16931 accepts a seller identifier, legal registration identifier or VAT identifier; the CIM asks for the tax ID. |
| CORE-07 | The invoice has at least one line | same | BR-16 |  |
| CORE-08 | Line net amount equals quantity times price | none | – | EN 16931 has no business rule for line net amount = quantity x price. |
| CORE-09 | Sum of line net amounts equals the total without VAT | same | BR-CO-10 |  |
| CORE-10 | VAT breakdown is consistent | same | BR-CO-14, BR-CO-17 |  |
| CORE-11 | Amount due equals the total with VAT minus prepaid amounts | same | BR-CO-16 |  |
| CORE-12 | A credit note references the original invoice | none | – | In EN 16931 the preceding invoice reference (BT-25) is optional. |
| CORE-13 | The invoice names the CIM as its specification | stricter | BR-01 | The specification identifier must name the CIM. |
| CORE-14 | The due date is a date on or after the issue date | none | – |  |
| CORE-15 | Units of measure are in the code list | stricter | BR-CL-23 | A subset of UN/ECE Recommendation 20. |
| CORE-16 | VAT category codes are in the code list | differs | BR-CL-17, BR-CL-18 | The CIM list also has AA (lower rate, used by Kestria); EN 16931 does not accept AA and writes a lower rate as category S with its own percentage. |
| CORE-17 | Each line's VAT category and rate appear in the VAT breakdown | stricter | BR-AE-01, BR-E-01, BR-S-01, BR-Z-01 | EN 16931 asks for a VAT breakdown per category; the CIM also matches the rate. |
| CORE-18 | Document totals follow from the lines, allowances, charges and VAT | same | BR-CO-11, BR-CO-12, BR-CO-13, BR-CO-15 |  |
| KS-01 | Seller tax ID is a Kestrian tax ID | stricter | BR-CO-09 | Country prefix (as BR-CO-09 asks) plus the Kestrian format. |
| KS-02 | Seller and buyer have KesNet endpoint IDs | stricter | BR-62, BR-63 | EN 16931 asks for a scheme only when an electronic address is given; Kestria requires both addresses with scheme KESNET. |
| KS-03 | A foreign-currency invoice states KSK as tax currency | none | – | In EN 16931 the VAT accounting currency (BT-6) is optional. |
| KS-04 | A foreign-currency invoice states the VAT total in KSK | stricter | BR-53 | Required for every foreign-currency invoice, in KSK. |
| KS-05 | VAT rates are valid for the tax point date | none | – | National VAT rates by date. |
| KS-06 | A public-sector invoice has a buyer reference | none | – | In EN 16931 the buyer reference (BT-10) is optional. |
| KS-07 | The invoice names the KesNet profile v3 | stricter | BR-01 | The specification identifier must name the KesNet profile. |
| KS-08 | Exempt VAT subtotals state an exemption reason | stricter | BR-E-10 | A reason text is required; EN 16931 accepts a text or a code. |
| OL-01 | Seller tax ID is an Orlavian tax ID | stricter | BR-CO-09 | Country prefix (as BR-CO-09 asks) plus the Orlavian format. |
| OL-02 | The invoice carries an ORTS QR payload | none | – | National QR payload. |
| OL-03 | The QR hash matches the invoice data | none | – | National QR payload. |
| OL-04 | A self-billed invoice references the self-billing agreement | none | – | National self-billing rule. |
| OL-05 | The issue time is present | none | – | EN 16931 has no issue time. |
| OL-06 | The issue time is a valid time hh:mm:ss | none | – | EN 16931 has no issue time. |
| OL-07 | A business buyer has an Orlavian tax ID | none | – | In EN 16931 the buyer VAT identifier is required only for some VAT categories. |
| OL-08 | The invoice names the ORTS profile v2 | stricter | BR-01 | The specification identifier must name the ORTS profile. |
| VD-01 | Seller tax ID is a valid Valdorian tax ID | stricter | BR-CO-09 | Country prefix (as BR-CO-09 asks) plus the Valdorian format and check digit. |
| VD-02 | Buyer tax ID is a valid Valdorian tax ID (B2B) | stricter | BR-CO-09 | Country prefix (as BR-CO-09 asks) plus the Valdorian format and check digit. |
| VD-03 | Invoice number follows the series format | stricter | BR-02 | A national invoice number format. |
| VD-04 | Zero-rated VAT lines state an exemption reason | differs | BR-E-10, BR-Z-10 | VD-04 asks for a reason on every 0 % subtotal; EN 16931 asks for one on exempt (E) subtotals (BR-E-10) and forbids one on zero-rated (Z) subtotals (BR-Z-10). |
| VD-05 | A cleared credit note references the original Clearance ID | none | – | National clearance. |
| VD-06 | B2B clearance scope can be determined (large taxpayers only until 30 June 2026) | none | – | National clearance scope. |
| VD-07 | A public-sector invoice states its due date | none | – | In EN 16931 the payment due date (BT-9) is optional. |
| VD-08 | A credit transfer states a valid payee IBAN | stricter | BR-50, BR-61 | The IBAN must also pass its check digits. |
| VD-09 | A cleared invoice carries a well-formed Clearance ID | none | – | National clearance. |
| VD-10 | The invoice names the VCP profile v2.1 | stricter | BR-01 | The specification identifier must name the VCP profile. |
