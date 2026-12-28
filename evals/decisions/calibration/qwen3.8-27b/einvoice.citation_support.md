# Calibration: einvoice.citation_support

Model `qwen3.8-27b`, prompt `898819b751e0`, 48 labelled cases, fitted temperature **T = 1.0** (2026-12-28).

| | accuracy | ECE | Brier |
|---|---|---|---|
| raw (T = 1) | 1.000 | 0.043 | 0.012 |
| calibrated, 5-fold cross-validated | 1.000 | 0.043 | 0.012 |

Risk-coverage (calibrated): the share of cases at or above each threshold and their accuracy.

| threshold | coverage | accuracy | n |
|---|---|---|---|
| 0.5 | 1.00 | 1.000 | 48 |
| 0.6 | 1.00 | 1.000 | 48 |
| 0.7 | 1.00 | 1.000 | 48 |
| 0.8 | 0.96 | 1.000 | 46 |
| 0.85 | 0.90 | 1.000 | 43 |
| 0.9 | 0.83 | 1.000 | 40 |
| 0.95 | 0.79 | 1.000 | 38 |
| 0.99 | 0.42 | 1.000 | 20 |

![Reliability diagram](einvoice.citation_support.svg)
