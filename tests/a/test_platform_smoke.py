"""Owner A smoke tests — real Atlys paths when available; CH-offline tolerant."""

from __future__ import annotations

from pathlib import Path

from lal_imli.config import get_settings
from lal_imli.contracts import SpecBundle
from lal_imli.instrumentation.designer import design
from lal_imli.instrumentation.profiler import profile
from lal_imli.platform_.context_agent import bootstrap, diff_context
from lal_imli.platform_.databases import land, promote
from lal_imli.platform_.quality import check_quality


def _spec() -> SpecBundle:
    settings = get_settings()
    spec_id = "01_express_checkout"
    spec_dir = Path(settings.atlys_package_dir) / "specs" / spec_id
    return SpecBundle(
        spec_id=spec_id,
        spec_md_path=str(spec_dir / "spec.md"),
        events_path=str(spec_dir / "events.ndjson"),
        feature_name="Express Checkout",
    )


def test_land_and_promote_return_table_names():
    raw_table = land(_spec())
    assert "raw" in raw_table
    assert raw_table.endswith("01_express_checkout_events")
    prod_table = promote("01_express_checkout", "staging.express_checkout_v1")
    assert "prod" in prod_table
    assert prod_table.endswith("01_express_checkout_events")


def test_quality_report_is_internally_consistent():
    raw = land(_spec())
    report = check_quality("01_express_checkout", raw)
    assert report.accepted + report.quarantined == report.total_rows
    assert report.total_rows >= 0


def test_bootstrap_returns_context_pack():
    pack = bootstrap()
    assert pack.version >= 1
    assert pack.markdown
    assert "K1" in pack.markdown or "conversion" in pack.markdown.lower()


def test_diff_context_returns_at_least_one_contradiction():
    spec = _spec()
    if not Path(spec.events_path).exists():
        return

    p = profile(spec)
    schema = design(spec, p, bootstrap())
    diff = diff_context(schema, p)
    assert len(diff.contradictions) >= 1
    assert any(diff.new_tables)
