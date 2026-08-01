"""Owner B smoke tests — real Atlys paths when the package is configured."""

from __future__ import annotations

from pathlib import Path

from lal_imli.config import get_settings
from lal_imli.contracts import SpecBundle
from lal_imli.instrumentation.designer import design
from lal_imli.instrumentation.profiler import profile
from lal_imli.instrumentation.test_suite import build_tests
from lal_imli.instrumentation.validator import validate
from lal_imli.platform_.context_agent import bootstrap
from lal_imli.platform_.databases import land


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


def test_profile_express_checkout_has_all_five_event_types():
    spec = _spec()
    if not Path(spec.events_path).exists():
        return
    p = profile(spec)
    assert len(p.event_types) == 5
    assert any(c.path == "payment.latency_ms" for c in p.columns)


def test_design_produces_create_table_ddl():
    spec = _spec()
    if not Path(spec.events_path).exists():
        return
    p = profile(spec)
    schema = design(spec, p, bootstrap())
    assert "CREATE TABLE" in schema.ddl
    assert "ORDER BY" in schema.ddl
    assert "event_type" in schema.ddl


def test_build_tests_covers_spec_questions():
    spec = _spec()
    if not Path(spec.spec_md_path).exists():
        return
    tests = build_tests(spec)
    assert len(tests) >= 1
    assert all(t.source == "spec" for t in tests)


def test_validate_returns_a_report_with_tests():
    spec = _spec()
    if not Path(spec.events_path).exists():
        return
    land(spec)  # raw table needed for create→load mapping
    p = profile(spec)
    schema = design(spec, p, bootstrap())
    report = validate(spec, schema, attempt=1)
    assert report.attempt == 1
    assert report.tests
    assert report.staging_table
