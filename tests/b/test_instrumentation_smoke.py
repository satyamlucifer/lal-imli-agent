"""Owner B smoke tests — replace/extend freely, this is your directory."""

from __future__ import annotations

from lal_imli.contracts import SpecBundle
from lal_imli.instrumentation.designer import design
from lal_imli.instrumentation.profiler import profile
from lal_imli.instrumentation.test_suite import build_tests
from lal_imli.instrumentation.validator import validate
from lal_imli.platform_.context_agent import bootstrap


def _spec() -> SpecBundle:
    return SpecBundle(spec_id="01_express_checkout", spec_md_path="x", events_path="y",
                       feature_name="Express Checkout")


def test_profile_express_checkout_has_all_five_event_types():
    p = profile(_spec())
    assert len(p.event_types) == 5
    assert any(c.path == "payment.latency_ms" for c in p.columns)


def test_design_produces_create_table_ddl():
    spec = _spec()
    p = profile(spec)
    schema = design(spec, p, bootstrap())
    assert "CREATE TABLE" in schema.ddl
    assert "ORDER BY" in schema.ddl


def test_build_tests_covers_spec_questions():
    tests = build_tests(_spec())
    assert len(tests) >= 1
    assert all(t.source == "spec" for t in tests)


def test_validate_returns_a_report_with_tests():
    spec = _spec()
    p = profile(spec)
    schema = design(spec, p, bootstrap())
    report = validate(spec, schema, attempt=1)
    assert report.attempt == 1
    assert report.tests
