"""Owner C smoke tests — replace/extend freely, this is your directory."""

from __future__ import annotations

from lal_imli.analytics.executor import execute_plan
from lal_imli.analytics.linker import link_known_issues
from lal_imli.analytics.planner import plan
from lal_imli.analytics.stats import chi_square_independence, cohens_h, two_proportion_z_test
from lal_imli.analytics.synthesizer import synthesize
from lal_imli.platform_.context_store import read_context


def test_plan_produces_at_least_one_query():
    items = plan("01_express_checkout", read_context())
    assert len(items) >= 1


def test_execute_plan_returns_evidence_rows():
    evidence = execute_plan(plan("01_express_checkout", read_context()))
    assert evidence
    assert all(e.n > 0 for e in evidence)


def test_linker_matches_the_ios_otp_fixture():
    assert link_known_issues("device_type", "ios", "otp_success_rate")
    assert link_known_issues("device_type", "android", "otp_success_rate") == []


def test_synthesize_produces_an_insight_with_evidence():
    context = read_context()
    evidence = execute_plan(plan("01_express_checkout", context))
    insights = synthesize("01_express_checkout", context, evidence)
    assert insights
    assert insights[0].evidence


def test_two_proportion_z_test_is_symmetric_in_magnitude():
    z1, p1 = two_proportion_z_test(90, 100, 80, 100)
    z2, p2 = two_proportion_z_test(80, 100, 90, 100)
    assert z1 == -z2
    assert p1 == p2


def test_chi_square_independence_on_a_2x2_table():
    chi2, p_value = chi_square_independence([[50, 50], [30, 70]])
    assert chi2 > 0
    assert 0 <= p_value <= 1


def test_cohens_h_zero_when_equal():
    assert cohens_h(0.5, 0.5) == 0.0
