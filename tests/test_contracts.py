"""FROZEN — contract round-trip tests. If you change contracts.py, these must
still pass (plus you need the all-four ack per docs/CONTRACTS.md). Add a new
test here when you add a new contract; don't relax an existing one.
"""

from __future__ import annotations

from datetime import UTC, datetime

from lal_imli.contracts import (
    ColumnProfile,
    ContextDiff,
    ContextPack,
    Contradiction,
    EvidenceRow,
    GateDecision,
    Insight,
    ProfileResult,
    QualityReport,
    QuestionTest,
    RunArtifacts,
    SchemaProposal,
    SpecBundle,
    ValidationReport,
)


def _roundtrip(model):
    cls = type(model)
    return cls.model_validate_json(model.model_dump_json())


def test_spec_bundle_roundtrip():
    m = SpecBundle(
        spec_id="01_express_checkout",
        spec_md_path="specs/01_express_checkout/spec.md",
        events_path="specs/01_express_checkout/events.ndjson",
        feature_name="Express Checkout",
    )
    assert _roundtrip(m) == m


def test_profile_result_roundtrip():
    col = ColumnProfile(
        path="payment.latency_ms", inferred_type="Nullable(UInt32)", cardinality=743,
        null_rate=0.85, top_k=[("2393", 3)], present_in_events=["express_payment_confirmed"],
    )
    m = ProfileResult(spec_id="01_express_checkout", event_types=["a", "b"], columns=[col], anomalies=["x"])
    assert _roundtrip(m) == m


def test_schema_proposal_roundtrip():
    m = SchemaProposal(
        version=1, ddl="CREATE TABLE t (id String) ENGINE = MergeTree ORDER BY id",
        mv_ddl=[], mapping_sql="INSERT INTO t SELECT 1", rationale={"order_by": "because"},
        order_by_reason="because",
    )
    assert _roundtrip(m) == m


def test_question_test_and_validation_report_roundtrip():
    qt = QuestionTest(question="q?", source="spec", sql="SELECT 1", passed=True, rows=1, ms=1.2, bytes_read=10)
    m = ValidationReport(attempt=1, staging_table="staging.t", errors=[], tests=[qt], rejects={"r": 1})
    assert _roundtrip(m) == m
    assert m.ok is True

    failing = ValidationReport(attempt=1, staging_table="staging.t", errors=["boom"], tests=[qt])
    assert failing.ok is False


def test_quality_report_roundtrip():
    m = QualityReport(total_rows=100, accepted=90, quarantined=10, by_rule={"dedup": 10}, notes=["n"])
    assert _roundtrip(m) == m


def test_context_pack_and_diff_roundtrip():
    pack = ContextPack(version=1, markdown="# ctx", table_count=8, metric_count=6, rendered_at=datetime.now(UTC))
    assert _roundtrip(pack).version == pack.version

    contradiction = Contradiction(
        claim="x carries y", source_ref="base_context.md#L1", evidence_sql="SELECT 1",
        evidence_result="nope", severity="high", status="open",
    )
    diff = ContextDiff(new_entities=[], new_metrics=["m"], new_tables=["t"], contradictions=[contradiction])
    assert _roundtrip(diff) == diff


def test_insight_and_evidence_roundtrip():
    ev = EvidenceRow(dimension="device_type", segment="ios", metric="rate", value=0.9,
                      baseline=0.93, p_value=0.01, n=100, query_id="q1")
    m = Insight(headline="h", so_what="sw", evidence=[ev], confidence=0.7, action="do x",
                caveats=["c"], query_ids=["q1"])
    assert _roundtrip(m) == m


def test_run_artifacts_and_gate_decision_roundtrip():
    profile = ProfileResult(spec_id="s", event_types=["e"], columns=[])
    schema = SchemaProposal(version=1, ddl="CREATE TABLE t (id String) ENGINE=MergeTree ORDER BY id",
                             mapping_sql="INSERT INTO t SELECT 1", order_by_reason="r")
    validation = ValidationReport(attempt=1, staging_table="staging.t")
    quality = QualityReport(total_rows=1, accepted=1, quarantined=0)
    diff = ContextDiff()
    m = RunArtifacts(run_id="s:2026-01-01T00:00:00", trace_url="http://x", spec_id="s",
                      profile=profile, schema=schema, validation=validation, quality=quality,
                      context_diff=diff, insights=[], out_dir="out/s/run")
    assert _roundtrip(m) == m

    gate = GateDecision(run_id="s:run", decision="approve", human_authored=False)
    assert _roundtrip(gate) == gate
