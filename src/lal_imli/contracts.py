"""FROZEN — the only shared types.

Every cross-boundary call between packages (platform_ / instrumentation /
analytics / ui) passes one of these Pydantic models. Nobody imports another
owner's internal classes; they import contracts.

RULE: changing a contract requires a message in the team channel + all four
owners' ack (see docs/CONTRACTS.md). Adding an optional field is free — it
can't break an existing caller. Renaming or removing a field, or narrowing a
type, is not free: it breaks whoever else is holding that model. Land those
as a single commit that touches only this file, then everyone rebases
immediately.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

# --------------------------------------------------------------------------
# Instrumentation Agent (Owner B) inputs/outputs
# --------------------------------------------------------------------------


class SpecBundle(BaseModel):
    """Everything the Instrumentation Agent needs to instrument one feature."""

    spec_id: str = Field(..., description="Directory name, e.g. '01_express_checkout'.")
    spec_md_path: str = Field(..., description="Path to spec.md within the problem package.")
    events_path: str = Field(..., description="Path to events.ndjson within the problem package.")
    extra_files: list[str] = Field(
        default_factory=list, description="Any other files bundled with the spec (rare)."
    )
    feature_name: str = Field(..., description="Human-readable feature name, e.g. 'Express Checkout'.")


class ColumnProfile(BaseModel):
    """Profile of one JSON path across a spec's raw events."""

    path: str = Field(..., description="Dotted JSON path, e.g. 'payment.latency_ms'.")
    inferred_type: str = Field(..., description="ClickHouse-flavoured inferred type, e.g. 'Float64'.")
    cardinality: int = Field(..., description="Distinct value count observed.")
    null_rate: float = Field(..., ge=0.0, le=1.0, description="Fraction of events missing this path.")
    min: Any | None = Field(default=None, description="Min value, for orderable types.")
    max: Any | None = Field(default=None, description="Max value, for orderable types.")
    top_k: list[tuple[Any, int]] = Field(
        default_factory=list, description="Up to k (value, count) pairs, most frequent first."
    )
    present_in_events: list[str] = Field(
        default_factory=list, description="Which event types in the spec carry this path."
    )


class ProfileResult(BaseModel):
    """Output of the profiler: what the raw events actually look like."""

    spec_id: str
    event_types: list[str] = Field(..., description="Distinct 'event' values seen in events.ndjson.")
    columns: list[ColumnProfile]
    anomalies: list[str] = Field(
        default_factory=list,
        description="Free-text flags: mixed types on one path, envelope fields missing, etc.",
    )


class SchemaProposal(BaseModel):
    """A candidate ClickHouse schema for a spec, produced by the designer."""

    version: int = Field(..., ge=1, description="Attempt number within this run, starts at 1.")
    ddl: str = Field(..., description="CREATE TABLE statement(s) for the new production table(s).")
    mv_ddl: list[str] = Field(
        default_factory=list, description="CREATE MATERIALIZED VIEW statements, if any earn their keep."
    )
    mapping_sql: str = Field(..., description="INSERT ... SELECT that maps raw events to the new schema.")
    rationale: dict[str, str] = Field(
        default_factory=dict,
        description="Keyed explanations, e.g. {'order_by': '...', 'partition': '...', 'types': '...'}.",
    )
    order_by_reason: str = Field(..., description="Why this ORDER BY key, specifically.")


# --------------------------------------------------------------------------
# Validation (Owner B)
# --------------------------------------------------------------------------


class QuestionTest(BaseModel):
    """One PM (or spec-derived) question turned into a runnable SQL check."""

    question: str
    source: Literal["spec", "pm"] = Field(..., description="Where the question came from.")
    sql: str
    passed: bool | None = Field(default=None, description="None until executed.")
    rows: int | None = None
    ms: float | None = Field(default=None, description="Wall-clock query time in milliseconds.")
    bytes_read: int | None = None


class ValidationReport(BaseModel):
    """Result of create -> load -> test for one schema attempt."""

    attempt: int = Field(..., ge=1)
    staging_table: str
    errors: list[str] = Field(default_factory=list)
    tests: list[QuestionTest] = Field(default_factory=list)
    rejects: dict[str, int] = Field(
        default_factory=dict, description="Rows rejected by rule name, e.g. {'malformed_json': 3}."
    )

    @property
    def ok(self) -> bool:
        return not self.errors and all(t.passed for t in self.tests)


# --------------------------------------------------------------------------
# Platform / quality (Owner A)
# --------------------------------------------------------------------------


class QualityReport(BaseModel):
    """Dedup / malformed / quarantine summary for a promotion."""

    total_rows: int
    accepted: int
    quarantined: int
    by_rule: dict[str, int] = Field(default_factory=dict, description="Quarantined-row count per rule.")
    notes: list[str] = Field(default_factory=list)


class ContextPack(BaseModel):
    """A rendered snapshot of the living context layer, as fed to an LLM prompt."""

    version: int = Field(..., ge=1)
    markdown: str = Field(..., description="The rendered context, ready to paste into a prompt.")
    table_count: int
    metric_count: int
    rendered_at: datetime


class Contradiction(BaseModel):
    """One suspected conflict between the context layer's claims and reality."""

    claim: str = Field(..., description="The claim from the context layer, verbatim or paraphrased.")
    source_ref: str = Field(..., description="Where the claim lives, e.g. 'base_context.md#L44'.")
    evidence_sql: str = Field(..., description="The query run to check the claim.")
    evidence_result: str = Field(..., description="Summarized result that contradicts (or fails to find) the claim.")
    severity: Literal["low", "medium", "high"] = "medium"
    status: Literal["open", "acknowledged", "resolved"] = "open"


class ContextDiff(BaseModel):
    """What changed in the context layer as of one run."""

    new_entities: list[str] = Field(default_factory=list)
    new_metrics: list[str] = Field(default_factory=list)
    new_tables: list[str] = Field(default_factory=list)
    contradictions: list[Contradiction] = Field(default_factory=list)


# --------------------------------------------------------------------------
# Analytics Agent (Owner C)
# --------------------------------------------------------------------------


class EvidenceRow(BaseModel):
    """One statistical data point backing an insight."""

    dimension: str = Field(..., description="Cut dimension, e.g. 'device_type'.")
    segment: str = Field(..., description="Segment value, e.g. 'ios'.")
    metric: str = Field(..., description="Metric name, e.g. 'otp_success_rate'.")
    value: float
    baseline: float | None = Field(default=None, description="Comparison value, e.g. overall rate.")
    p_value: float | None = Field(default=None, ge=0.0, le=1.0)
    n: int = Field(..., description="Sample size backing this row.")
    query_id: str = Field(..., description="ClickHouse query_id this row was computed from, for the trace.")


class Insight(BaseModel):
    """One PM-readable finding."""

    headline: str = Field(..., description="One sentence, numbers included.")
    so_what: str = Field(..., description="Why this matters — the business implication.")
    evidence: list[EvidenceRow]
    confidence: float = Field(..., ge=0.0, le=1.0)
    action: str = Field(..., description="A concrete recommended next step.")
    caveats: list[str] = Field(default_factory=list)
    query_ids: list[str] = Field(default_factory=list, description="All ClickHouse query_ids behind this insight.")


# --------------------------------------------------------------------------
# Orchestration (pipeline.py, shared)
# --------------------------------------------------------------------------


class RunArtifacts(BaseModel):
    """Everything produced by one end-to-end pipeline run, written to out/<spec>/<run>/."""

    run_id: str = Field(..., description="'<spec_id>:<utc_iso>', see tracing.new_run().")
    trace_url: str
    spec_id: str
    profile: ProfileResult
    schema: SchemaProposal
    validation: ValidationReport
    quality: QualityReport
    context_diff: ContextDiff
    insights: list[Insight]
    out_dir: str


class GateDecision(BaseModel):
    """A human (or auto-approve) decision at the schema-approval gate."""

    run_id: str
    decision: Literal["approve", "revise"]
    comment: str = ""
    added_questions: list[str] = Field(
        default_factory=list, description="Extra PM questions to fold into the next validation attempt."
    )
    human_authored: bool = Field(
        ..., description="False when AUTO_APPROVE produced this decision headlessly."
    )
