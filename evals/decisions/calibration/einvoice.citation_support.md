# Calibration: einvoice.citation_support

Model `gemma-4-26b-a4b-it`, prompt `898819b751e0`, 48 labelled cases, fitted temperature **T = 3.233** (2026-12-28).

| | accuracy | ECE | Brier |
|---|---|---|---|
| raw (T = 1) | 0.958 | 0.039 | 0.072 |
| calibrated, 5-fold cross-validated | 0.958 | 0.029 | 0.074 |

Risk-coverage (calibrated): the share of cases at or above each threshold and their accuracy.

| threshold | coverage | accuracy | n |
|---|---|---|---|
| 0.5 | 1.00 | 0.958 | 48 |
| 0.6 | 1.00 | 0.958 | 48 |
| 0.7 | 1.00 | 0.958 | 48 |
| 0.8 | 1.00 | 0.958 | 48 |
| 0.85 | 0.98 | 0.957 | 47 |
| 0.9 | 0.96 | 0.978 | 46 |
| 0.95 | 0.92 | 0.977 | 44 |
| 0.99 | 0.83 | 0.975 | 40 |

![Reliability diagram](einvoice.citation_support.svg)
