"""OWNER A — the context layer's storage. Chosen design: ClickHouse tables in
`ctx` (not a file, not a vector store) — the context layer describes the SAME
data the analytics agent already queries, so keeping it queryable alongside
that data means a contradiction check is just another SQL query, and every
context edit is naturally versioned (append-only, `version` column) with no
extra infra. See docs/ARCHITECTURE.md for the tradeoffs against a flat file.

Tables:
- ctx.context_versions(version UInt32, markdown String, table_count UInt32,
  metric_count UInt32, rendered_at DateTime)  — one row per bootstrap/diff cycle
- ctx.contradictions(claim String, source_ref String, evidence_sql String,
  evidence_result String, severity String, status String, detected_at DateTime)
"""

from __future__ import annotations

from datetime import UTC, datetime

from lal_imli import ch
from lal_imli.contracts import ContextPack
from lal_imli.tracing import traced

CTX_VERSIONS_DDL = """
CREATE TABLE IF NOT EXISTS {db}.context_versions
(
    version UInt32,
    markdown String,
    table_count UInt32,
    metric_count UInt32,
    rendered_at DateTime
)
ENGINE = ReplacingMergeTree(version)
ORDER BY version
"""

CTX_CONTRADICTIONS_DDL = """
CREATE TABLE IF NOT EXISTS {db}.contradictions
(
    claim String,
    source_ref String,
    evidence_sql String,
    evidence_result String,
    severity LowCardinality(String),
    status LowCardinality(String),
    detected_at DateTime DEFAULT now()
)
ENGINE = MergeTree
ORDER BY (status, severity, detected_at)
"""


def ensure_schema() -> None:
    """Idempotently create the ctx.* tables. Real, not a stub — cheap and safe to call every run."""
    ch.command(CTX_VERSIONS_DDL.format(db=ch.db("ctx")))
    ch.command(CTX_CONTRADICTIONS_DDL.format(db=ch.db("ctx")))


# STUB — OWNER A replaces this
_FIXTURE_MARKDOWN = """\
# Context Pack v1 (fixture)

## Entities
- User (user_id), Application (application_id), Destination (destination)

## Metrics
- conversion_rate = purchase_completed / sessions
- drop_off_rate(stage) = 1 - stage(N+1) / stage(N)

## Known issues
- K1: iOS WebKit OTP autofill regression — watch pay_now_clicked -> purchase_completed on iOS.
"""


# STUB — OWNER A replaces this
@traced("platform.read_context", kind="tool")
def read_context() -> ContextPack:
    """Read the latest context pack. Real version SELECTs the max(version) row
    from ctx.context_versions; falls back to bootstrapping from base_context.md
    if the table is empty (see context_agent.bootstrap()).
    """
    return ContextPack(
        version=1,
        markdown=_FIXTURE_MARKDOWN,
        table_count=8,
        metric_count=6,
        rendered_at=datetime.now(UTC),
    )


# STUB — OWNER A replaces this
@traced("platform.write_context", kind="tool")
def write_context(pack: ContextPack) -> None:
    """Persist a new context pack version. Real version INSERTs into
    ctx.context_versions (ReplacingMergeTree keyed on version — append-only).
    """
    return None
