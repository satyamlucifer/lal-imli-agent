"""OWNER C — statistical primitives: z-test for proportions, chi-square for
independence, Cohen's h for effect size. These are real, generic math (no LLM,
no fixture data) — pure functions over aggregates the executor already pulled
out of ClickHouse, per base_context.md's "push aggregation into ClickHouse,
interpret the aggregates" guidance.
"""

from __future__ import annotations

import math

from scipy import stats as scipy_stats


def two_proportion_z_test(count_a: int, n_a: int, count_b: int, n_b: int) -> tuple[float, float]:
    """Two-sample z-test for a difference in proportions. Returns (z, p_value)."""
    if n_a == 0 or n_b == 0:
        return 0.0, 1.0
    p_a, p_b = count_a / n_a, count_b / n_b
    p_pool = (count_a + count_b) / (n_a + n_b)
    se = math.sqrt(p_pool * (1 - p_pool) * (1 / n_a + 1 / n_b))
    if se == 0:
        return 0.0, 1.0
    z = (p_a - p_b) / se
    p_value = 2 * (1 - scipy_stats.norm.cdf(abs(z)))
    return z, p_value


def chi_square_independence(table: list[list[int]]) -> tuple[float, float]:
    """Chi-square test of independence over a contingency table. Returns (chi2, p_value)."""
    chi2, p_value, _dof, _expected = scipy_stats.chi2_contingency(table)
    return chi2, p_value


def cohens_h(p_a: float, p_b: float) -> float:
    """Effect size for a difference between two proportions (Cohen's h)."""
    phi_a = 2 * math.asin(math.sqrt(max(0.0, min(1.0, p_a))))
    phi_b = 2 * math.asin(math.sqrt(max(0.0, min(1.0, p_b))))
    return phi_a - phi_b


def min_n_ok(n: int, min_n: int = 30) -> bool:
    """Minimum-sample guard — small-n segments must not be flagged significant."""
    return n >= min_n


def rate_delta(p_a: float, p_b: float) -> float:
    """Simple effect size as a difference in proportions."""
    return p_a - p_b
