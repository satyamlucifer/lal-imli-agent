"""Owner C tests — C1–C4 rubric done-whens + smoke coverage."""

from __future__ import annotations

import pytest

from lal_imli.analytics.constants import score_confidence
from lal_imli.analytics.executor import _fixture_evidence, _rate_rows_to_evidence, execute_plan
from lal_imli.analytics.linker import link_from_context, link_known_issues
from lal_imli.analytics.planner import (
    PlanValidationError,
    QueryPlanItem,
    detect_cross_table,
    plan,
    validate_plan,
)
from lal_imli.analytics.stats import (
    chi_square_independence,
    cohens_h,
    min_n_ok,
    two_proportion_z_test,
)
from lal_imli.analytics.synthesizer import render_insights_md, synthesize
from lal_imli.ch import ResultTooLarge
from lal_imli.contracts import ContextPack, EvidenceRow
from lal_imli.platform_.context_store import read_context


# ── C1 planner ────────────────────────────────────────────────────────────────

def test_plan_produces_at_least_one_query():
    items = plan("01_express_checkout", read_context())
    assert len(items) >= 1


def test_plan_contains_cross_table_query():
    items = plan("01_express_checkout", read_context())
    assert any(i.cross_table for i in items), "every plan must have ≥1 cross_table query"


def test_validate_plan_rejects_isolation_only():
    with pytest.raises(PlanValidationError):
        validate_plan(
            [
                QueryPlanItem(
                    name="iso",
                    sql="SELECT count() FROM prod.01_express_checkout_events",
                    dimension="all",
                    cross_table=False,
                )
            ]
        )


def test_detect_cross_table_on_purchase_join():
    sql = (
        "SELECT e.device_type FROM prod.01_express_checkout_events e "
        "JOIN prod.purchase_completed p ON e.application_id = p.application_id"
    )
    assert detect_cross_table(
        sql,
        [],
        ["prod.01_express_checkout_events"],
        ["prod.purchase_completed", "prod.pay_now_clicked"],
    )


# ── C2 executor + stats ───────────────────────────────────────────────────────

def test_execute_plan_returns_evidence_rows():
    evidence = execute_plan(plan("01_express_checkout", read_context()))
    assert evidence
    assert all(e.n > 0 for e in evidence)
    assert all(e.query_id for e in evidence)


def test_rate_rows_ios_significant_large_n():
    # ~83.6% vs 100% style gap on large n → significant
    rows = _rate_rows_to_evidence(
        query_id="q_otp",
        dimension="device_type",
        metric="otp_success_rate",
        columns=["segment", "rate", "n", "successes"],
        rows=[
            ("ios", 0.836, 351, 293),
            ("android", 1.0, 351, 351),
        ],
    )
    ios = next(r for r in rows if r.segment == "ios")
    assert ios.query_id == "q_otp"
    assert ios.p_value is not None and ios.p_value < 0.05


def test_rate_rows_small_n_not_significant():
    rows = _rate_rows_to_evidence(
        query_id="q_tiny",
        dimension="device_type",
        metric="otp_success_rate",
        columns=["segment", "rate", "n", "successes"],
        rows=[
            ("ios", 0.5, 6, 3),
            ("android", 1.0, 6, 6),
        ],
        min_n=30,
    )
    ios = next(r for r in rows if r.segment == "ios")
    assert ios.p_value == 1.0  # min-n guard
    assert not min_n_ok(ios.n, 30)


def test_result_too_large_message_mentions_aggregate(monkeypatch):
    from lal_imli.analytics import executor as ex
    from lal_imli.analytics.planner import QueryPlanItem

    def boom(sql: str, params=None):
        raise ResultTooLarge("query returned 100000 rows, exceeds cap of 100000")

    monkeypatch.setattr(ex.ch, "query", boom)
    with pytest.raises(ResultTooLarge) as ei:
        ex._execute_one(
            QueryPlanItem(name="dump", sql="SELECT * FROM t", dimension="x")
        )
    assert "aggregate harder" in str(ei.value).lower() or "Rewrite" in str(ei.value)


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


# ── C3 linker + confidence ────────────────────────────────────────────────────

def test_linker_matches_the_ios_otp_fixture():
    assert link_known_issues("device_type", "ios", "otp_success_rate")
    assert link_known_issues("device_type", "android", "otp_success_rate") == []


def test_link_from_context_parses_k1():
    ctx = read_context()
    refs = link_from_context(ctx, dimension="device_type", segment="ios", metric="otp_success_rate")
    assert refs
    assert refs[0].startswith("K1")


def test_confidence_high_with_match_large_n():
    conf = score_confidence(
        effect_size=0.164,
        p_value=1e-9,
        n=702,
        context_match=True,
        significant=True,
    )
    assert conf >= 0.85


def test_confidence_low_small_n_no_match():
    conf = score_confidence(
        effect_size=0.4,
        p_value=0.01,
        n=12,
        context_match=False,
        significant=False,
    )
    assert conf < 0.4


# ── C4 synthesizer ────────────────────────────────────────────────────────────

def test_synthesize_produces_an_insight_with_evidence():
    context = read_context()
    evidence = execute_plan(plan("01_express_checkout", context))
    insights = synthesize("01_express_checkout", context, evidence)
    assert insights
    assert insights[0].evidence
    assert insights[0].query_ids
    assert 0.0 <= insights[0].confidence <= 1.0


def test_synthesize_ios_cites_k1():
    context = read_context()
    evidence = _fixture_evidence()
    insights = synthesize("01_express_checkout", context, evidence)
    assert insights
    blob = insights[0].so_what + insights[0].action + insights[0].headline
    assert "K1" in blob
    assert insights[0].query_ids
    assert insights[0].confidence > 0


def test_render_insights_md_is_pm_readable():
    evidence = _fixture_evidence()
    insights = synthesize("01_express_checkout", read_context(), evidence)
    md = render_insights_md(insights, spec_id="01_express_checkout")
    assert "# Insights" in md
    assert "query_id" in md.lower() or "Query IDs" in md
    assert "Action" in md
    assert "SELECT" not in md
