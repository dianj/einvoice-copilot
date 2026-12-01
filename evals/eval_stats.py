"""Statistics for the eval report: how sure a pass rate is (Wilson 95 % interval) and how consistent (pass^k)."""
import math
from collections import defaultdict

Z = 1.96   # 95 %


def wilson(passed: int, n: int) -> tuple[float, float]:
    """Wilson score interval: behaves at 0 % and 100 % (43/43 is 0.918-1.0, not "100 %")."""
    if n == 0:
        return 0.0, 0.0
    p = passed / n
    centre = (p + Z * Z / (2 * n)) / (1 + Z * Z / n)
    half = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / (1 + Z * Z / n)
    return max(0.0, centre - half), min(1.0, centre + half)


def graded(runs: list[dict]) -> tuple[int, int]:
    """(passed, graded runs): an LM Studio / infrastructure error says nothing about the behaviour."""
    scored = [r for r in runs if r["outcome"] != "infra"]
    return sum(r["outcome"] == "pass" for r in scored), len(scored)


def pass_hat_k(runs: list[dict]) -> tuple[int, int, int]:
    """(cases that passed in every run, cases, k): the share a user would see succeed every time, not on average."""
    by_case = defaultdict(list)
    for r in runs:
        by_case[r["case"]].append(r["outcome"] == "pass")
    k = max((len(v) for v in by_case.values()), default=0)
    return sum(all(v) for v in by_case.values()), len(by_case), k


def interval_text(passed: int, n: int) -> str:
    low, high = wilson(passed, n)
    return f"{100 * low:.0f}–{100 * high:.0f} %"
