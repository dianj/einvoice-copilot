"""The eval report's statistics: Wilson 95 % intervals and pass^k."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "evals"))

import eval_stats  # noqa: E402


@pytest.mark.parametrize("passed, n, low, high", [
    (43, 43, 0.918, 1.0),       # all passed is not "100 % for sure"
    (84, 86, 0.919, 0.994),
    (0, 10, 0.0, 0.278),
    (5, 10, 0.237, 0.763),
])
def test_wilson_interval(passed, n, low, high):
    lo, hi = eval_stats.wilson(passed, n)
    assert (round(lo, 3), round(hi, 3)) == (low, high)


def test_wilson_of_nothing():
    assert eval_stats.wilson(0, 0) == (0.0, 0.0)


def test_pass_hat_k_counts_cases_where_every_run_passed():
    runs = [{"case": "a", "outcome": "pass"}, {"case": "a", "outcome": "pass"},
            {"case": "b", "outcome": "pass"}, {"case": "b", "outcome": "fail"},
            {"case": "c", "outcome": "fail"}, {"case": "c", "outcome": "fail"}]
    assert eval_stats.pass_hat_k(runs) == (1, 3, 2)          # 1 of 3 cases passed in all 2 runs
    assert eval_stats.pass_hat_k([{"case": "a", "outcome": "pass"}]) == (1, 1, 1)


def test_infra_errors_are_left_out_of_the_rate():
    runs = [{"case": "a", "outcome": "pass"}, {"case": "b", "outcome": "infra"}, {"case": "c", "outcome": "fail"}]
    assert eval_stats.graded(runs) == (1, 2)
