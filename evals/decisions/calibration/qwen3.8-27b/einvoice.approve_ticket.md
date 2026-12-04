# Calibration: einvoice.approve_ticket

Model `qwen3.8-27b`, prompt `9c952d06c491`, 26 labelled cases, fitted temperature **T = 1.0** (2026-12-03).

| | accuracy | ECE | Brier |
|---|---|---|---|
| raw (T = 1) | 1.000 | 0.003 | 0.000 |
| calibrated, 5-fold cross-validated | 1.000 | 0.003 | 0.000 |

Risk-coverage (calibrated): the share of cases at or above each threshold and their accuracy.

| threshold | coverage | accuracy | n |
|---|---|---|---|
| 0.5 | 1.00 | 1.000 | 26 |
| 0.6 | 1.00 | 1.000 | 26 |
| 0.7 | 1.00 | 1.000 | 26 |
| 0.8 | 1.00 | 1.000 | 26 |
| 0.85 | 1.00 | 1.000 | 26 |
| 0.9 | 1.00 | 1.000 | 26 |
| 0.95 | 1.00 | 1.000 | 26 |
| 0.99 | 0.85 | 1.000 | 22 |

Cases labelled *unclear* (graded by action, not label): 6.

![Reliability diagram](einvoice.approve_ticket.svg)
