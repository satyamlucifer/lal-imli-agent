"""
Shared Pydantic schemas used across agents and API layers.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


# ─── Enums ─────────────────────────────────────────────────────────────────────

class AgentStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"


class ConfidenceLevel(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


# ─── Instrumentation ───────────────────────────────────────────────────────────

class FeatureSpec(BaseModel):
    """Raw feature specification provided by the user / product team."""

    title: str = Field(..., description="Short feature name, e.g. 'Express Checkout'")
    description: str = Field(..., description="Full feature spec text")
    raw_event_samples: list[dict[str, Any]] = Field(
        default_factory=list,
        description="Example event payloads the feature will emit",
    )
    metadata: dict[str, Any] = Field(default_factory=dict)


class TableSchema(BaseModel):
    """Agent-generated ClickHouse table schema."""

    table_name: str
    ddl: str = Field(..., description="Full CREATE TABLE ... DDL statement")
    ordering_key: list[str]
    partition_by: str | None = None
    ttl_expression: str | None = None
    materialized_views: list[str] = Field(default_factory=list)
    rationale: str = Field(..., description="Why these design choices were made")


class InstrumentationResult(BaseModel):
    """Result returned after the Instrumentation Agent finishes."""

    run_id: str
    feature_title: str
    status: AgentStatus
    schema: TableSchema | None = None
    executed_at: datetime | None = None
    trace_url: str | None = None
    error: str | None = None


# ─── Analytics ─────────────────────────────────────────────────────────────────

class AnalyticsQuery(BaseModel):
    """User request to the Analytics Agent."""

    question: str = Field(..., description="Natural-language question to answer")
    tables: list[str] = Field(default_factory=list, description="Tables to scope the analysis to")
    time_range_days: int = Field(default=30, ge=1, le=365)


class Insight(BaseModel):
    """A single actionable insight produced by the Analytics Agent."""

    title: str
    summary: str = Field(..., description="Plain-English insight for a product audience")
    sql_used: str | None = None
    confidence: ConfidenceLevel = ConfidenceLevel.MEDIUM
    supporting_data: dict[str, Any] = Field(default_factory=dict)
    context_refs: list[str] = Field(
        default_factory=list,
        description="Context layer keys referenced to produce this insight",
    )


class AnalyticsResult(BaseModel):
    run_id: str
    question: str
    status: AgentStatus
    insights: list[Insight] = Field(default_factory=list)
    trace_url: str | None = None
    error: str | None = None


# ─── Context ───────────────────────────────────────────────────────────────────

class ContextEntry(BaseModel):
    """A single entry in the living context layer."""

    key: str
    value: str
    category: str = Field(..., description="e.g. 'metric', 'entity', 'known_issue'")
    source: str = Field(..., description="Who / what created this entry")
    version: int = 1
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class ContextDiff(BaseModel):
    """Changelog entry produced when the context layer is updated."""

    added: list[ContextEntry] = Field(default_factory=list)
    modified: list[ContextEntry] = Field(default_factory=list)
    removed: list[str] = Field(default_factory=list)
    contradictions: list[str] = Field(default_factory=list)
    timestamp: datetime = Field(default_factory=datetime.utcnow)
