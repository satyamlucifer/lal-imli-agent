"""Owner A smoke tests — replace/extend freely, this is your directory."""

from __future__ import annotations

from lal_imli.contracts import SpecBundle
from lal_imli.platform_.context_agent import bootstrap, diff_context
from lal_imli.platform_.databases import land, promote
from lal_imli.platform_.quality import check_quality
from lal_imli.instrumentation.designer import design
from lal_imli.instrumentation.profiler import profile


def _spec() -> SpecBundle:
    return SpecBundle(spec_id="01_express_checkout", spec_md_path="x", events_path="y",
                       feature_name="Express Checkout")


def test_land_and_promote_return_table_names():
    raw_table = land(_spec())
    assert "raw" in raw_table
    prod_table = promote("01_express_checkout", "staging.t")
    assert "prod" in prod_table


def test_quality_report_is_internally_consistent():
    report = check_quality("01_express_checkout", "raw.t")
    assert report.accepted + report.quarantined == report.total_rows


def test_bootstrap_returns_context_pack():
    pack = bootstrap()
    assert pack.version >= 1
    assert pack.markdown


def test_diff_context_returns_at_least_one_contradiction():
    spec = _spec()
    p = profile(spec)
    schema = design(spec, p, bootstrap())
    diff = diff_context(schema, p)
    assert len(diff.contradictions) >= 1
