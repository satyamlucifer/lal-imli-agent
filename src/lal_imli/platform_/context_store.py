"""OWNER A — the context layer's storage in ClickHouse `ctx` database.

Tables:
- ctx.context_versions(version, markdown, table_count, metric_count, rendered_at)
- ctx.contradictions(...)
"""

from __future__ import annotations

from datetime import UTC, datetime

from lal_imli import ch
from lal_imli.contracts import ContextPack, Contradiction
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


def ensure_schema() -> None:
    """Idempotently create the ctx.* tables."""
    try:
        ch.command(f"CREATE DATABASE IF NOT EXISTS {ch.db('ctx')}")
        ch.command(CTX_VERSIONS_DDL.format(db=ch.db("ctx")))
        ch.command(CTX_CONTRADICTIONS_DDL.format(db=ch.db("ctx")))
    except Exception:  # noqa: BLE001
        pass


def _fixture_pack() -> ContextPack:
    return ContextPack(
        version=1,
        markdown=_FIXTURE_MARKDOWN,
        table_count=8,
        metric_count=6,
        rendered_at=datetime.now(UTC),
    )


@traced("platform.read_context", kind="tool")
def read_context() -> ContextPack:
    """Read the latest context pack from ctx.context_versions (max version)."""
    ensure_schema()
    db = ch.db("ctx")
    try:
        result = ch.query(
            f"SELECT version, markdown, table_count, metric_count, rendered_at "
            f"FROM {db}.context_versions ORDER BY version DESC LIMIT 1"
        )
    except Exception:  # noqa: BLE001
        return _fixture_pack()

    if not result.rows:
        return _fixture_pack()

    version, markdown, table_count, metric_count, rendered_at = result.rows[0]
    if isinstance(rendered_at, datetime) and rendered_at.tzinfo is None:
        rendered_at = rendered_at.replace(tzinfo=UTC)
    elif not isinstance(rendered_at, datetime):
        rendered_at = datetime.now(UTC)

    return ContextPack(
        version=int(version),
        markdown=str(markdown),
        table_count=int(table_count),
        metric_count=int(metric_count),
        rendered_at=rendered_at,
    )


@traced("platform.write_context", kind="tool")
def write_context(pack: ContextPack) -> None:
    """Persist a new context pack version into ctx.context_versions."""
    ensure_schema()
    db = ch.db("ctx")
    rendered = pack.rendered_at.astimezone(UTC).replace(tzinfo=None) if pack.rendered_at.tzinfo else pack.rendered_at
    try:
        ch.command(
            f"INSERT INTO {db}.context_versions "
            f"(version, markdown, table_count, metric_count, rendered_at) VALUES "
            f"({{v:UInt32}}, {{m:String}}, {{tc:UInt32}}, {{mc:UInt32}}, {{ra:DateTime}})",
            {
                "v": pack.version,
                "m": pack.markdown,
                "tc": pack.table_count,
                "mc": pack.metric_count,
                "ra": rendered,
            },
        )
    except Exception:  # noqa: BLE001
        return


def write_contradictions(items: list[Contradiction]) -> None:
    """Append contradiction rows into ctx.contradictions."""
    if not items:
        return
    ensure_schema()
    db = ch.db("ctx")
    for c in items:
        try:
            ch.command(
                f"INSERT INTO {db}.contradictions "
                f"(claim, source_ref, evidence_sql, evidence_result, severity, status) VALUES "
                f"({{c:String}}, {{s:String}}, {{q:String}}, {{e:String}}, {{sev:String}}, {{st:String}})",
                {
                    "c": c.claim,
                    "s": c.source_ref,
                    "q": c.evidence_sql,
                    "e": c.evidence_result,
                    "sev": c.severity,
                    "st": c.status,
                },
            )
        except Exception:  # noqa: BLE001
            continue
