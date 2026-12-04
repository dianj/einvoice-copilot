# Calibration: einvoice.route

Model `qwen3.8-27b`, prompt `b265c2d1ee5c`, 30 labelled cases, fitted temperature **T = 1.0** (2026-12-03).

| | accuracy | ECE | Brier |
|---|---|---|---|
| raw (T = 1) | 1.000 | 0.027 | 0.001 |
| calibrated, 5-fold cross-validated | 1.000 | 0.027 | 0.001 |

Risk-coverage (calibrated): the share of cases at or above each threshold and their accuracy.

| threshold | coverage | accuracy | n |
|---|---|---|---|
| 0.5 | 1.00 | 1.000 | 30 |
| 0.6 | 0.97 | 1.000 | 29 |
| 0.7 | 0.97 | 1.000 | 29 |
| 0.8 | 0.97 | 1.000 | 29 |
| 0.85 | 0.97 | 1.000 | 29 |
| 0.9 | 0.97 | 1.000 | 29 |
| 0.95 | 0.93 | 1.000 | 28 |
| 0.99 | 0.70 | 1.000 | 21 |

Cases labelled *unclear* (graded by action, not label): 6.

![Reliability diagram](einvoice.route.svg)
