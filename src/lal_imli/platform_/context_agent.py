"""OWNER A — the Context Agent: bootstrap from base_context.md, diff schemas,
and surface contradictions against live ClickHouse columns.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path

from lal_imli import ch
from lal_imli.config import get_settings
from lal_imli.contracts import ContextDiff, ContextPack, Contradiction, ProfileResult, SchemaProposal
from lal_imli.platform_.context_store import read_context, write_context, write_contradictions
from lal_imli.tracing import traced


def _normalize_known_issues(markdown: str) -> str:
    """Rewrite numbered K-issues into bullet form C's linker parses (`- K1: ...`)."""
    lines: list[str] = []
    for line in markdown.splitlines():
        m = re.match(
            r"^\s*\d+\.\s+\*\*(K\d+)\s*[—–:-]+\s*(.+?)\*\*\.?\s*(.*)$",
            line,
        )
        if m:
            kid, title, rest = m.group(1), m.group(2).rstrip("."), m.group(3).strip()
            desc = f"{title}. {rest}".strip() if rest else title
            lines.append(f"- {kid}: {desc}")
            continue
        m2 = re.match(r"^\s*\d+\.\s+\*\*(K\d+)\s*[—–:-]+\s*(.+)$", line)
        if m2:
            lines.append(f"- {m2.group(1)}: {m2.group(2).strip().rstrip('*').strip()}")
            continue
        lines.append(line)
    return "\n".join(lines)


def _count_metrics(markdown: str) -> int:
    return len(re.findall(r"(?im)^\*\*[^*]+rate\*\*|^-\s+\w+_rate\b", markdown))


def _count_tables(markdown: str) -> int:
    # Eight baseline tables named in backticks in section 3, plus any prod.* mentions.
    found = set(re.findall(r"`([a-z_]+)`", markdown.lower()))
    baseline = {
        "destination_card_clicked",
        "application_started",
        "document_uploaded",
        "purchase_completed",
        "search_typed",
        "landing_page_scrolled",
        "auth_completed",
        "pay_now_clicked",
    }
    return max(len(found & baseline), 8 if "eight raw event" in markdown.lower() else len(found & baseline))


def _load_base_context_md() -> str | None:
    settings = get_settings()
    path = Path(settings.atlys_package_dir) / "base_context.md"
    if not path.exists():
        return None
    return path.read_text()


@traced("platform.context_agent.bootstrap", kind="agent")
def bootstrap() -> ContextPack:
    """Build / load the context pack from base_context.md + ctx store."""
    existing = read_context()
    # If store already has a non-fixture pack (version > 1 or real markdown length), keep it.
    raw = _load_base_context_md()
    if raw is None:
        return existing

    markdown = _normalize_known_issues(raw)
    # Prefer persisted pack when it already embeds base_context content.
    if existing.version >= 1 and "K1" in existing.markdown and len(existing.markdown) > 500:
        return existing

    pack = ContextPack(
        version=max(existing.version, 1),
        markdown=markdown,
        table_count=_count_tables(markdown) or 8,
        metric_count=_count_metrics(markdown) or 6,
        rendered_at=datetime.now(UTC),
    )
    # Bump version when writing fresh bootstrap so ReplacingMergeTree keeps it.
    if existing.markdown != pack.markdown or len(existing.markdown) < 200:
        pack = pack.model_copy(update={"version": max(existing.version, 1)})
        write_context(pack)
    return pack


def _describe_columns(table: str) -> list[str] | None:
    try:
        result = ch.query(f"DESCRIBE TABLE {table}")
    except Exception:  # noqa: BLE001
        return None
    if not result.rows:
        return []
    # DESCRIBE returns name as first column
    return [str(r[0]) for r in result.rows]


def _new_metrics_from_profile(profile: ProfileResult) -> list[str]:
    metrics = [f"{profile.spec_id}_conversion_rate"]
    paths = {c.path for c in profile.columns}
    if "otp_success" in paths:
        metrics.append("otp_success_rate")
    if "payment.latency_ms" in paths or "payment_latency_ms" in paths:
        metrics.append("express_p50_latency_ms")
    return metrics


def _entities_from_profile(profile: ProfileResult) -> list[str]:
    entities: list[str] = []
    paths = {c.path for c in profile.columns}
    if "application_id" in paths:
        entities.append("Application")
    if "user_id" in paths:
        entities.append("User")
    if "destination" in paths:
        entities.append("Destination")
    return entities


@traced("platform.context_agent.diff_context", kind="agent")
def diff_context(schema: SchemaProposal, profile: ProfileResult) -> ContextDiff:
    """Diff a new schema proposal against the current context pack."""
    prod_table = f"{ch.db('prod')}.{profile.spec_id}_events"
    contradictions: list[Contradiction] = []

    # Known prose contradiction: section 2 claims visa_issuance_eta_days on application_started.
    evidence_sql = f"DESCRIBE TABLE {ch.db('prod')}.application_started"
    cols = _describe_columns(f"{ch.db('prod')}.application_started")
    if cols is None:
        # Offline / table missing — still surface the documented contradiction.
        contradictions.append(
            Contradiction(
                claim=(
                    "application_started carries visa_issuance_eta_days "
                    "(base_context.md section 2, 'Application')"
                ),
                source_ref="base_context.md#L44",
                evidence_sql=evidence_sql,
                evidence_result=(
                    "Could not DESCRIBE prod.application_started (table missing or CH offline). "
                    "Section 4 says ETA is reported by fulfilment systems — not computable from "
                    "funnel tables — contradicting section 2's claim."
                ),
                severity="high",
                status="open",
            )
        )
    elif "visa_issuance_eta_days" not in cols:
        contradictions.append(
            Contradiction(
                claim=(
                    "application_started carries visa_issuance_eta_days "
                    "(base_context.md section 2, 'Application')"
                ),
                source_ref="base_context.md#L44",
                evidence_sql=evidence_sql,
                evidence_result=(
                    f"DESCRIBE returned {len(cols)} columns; visa_issuance_eta_days absent. "
                    "Section 4's on-time-delivery definition says ETA is fulfilment-side only."
                ),
                severity="high",
                status="open",
            )
        )

    # Schema DDL should mention event_type if it claims to be a feature fact table.
    if "event_type" not in schema.ddl and profile.event_types:
        contradictions.append(
            Contradiction(
                claim="Feature fact tables must include event_type LowCardinality(String)",
                source_ref="instrumentation/rulebook.py#R2",
                evidence_sql="-- schema.ddl inspection",
                evidence_result="event_type missing from proposed DDL",
                severity="medium",
                status="open",
            )
        )

    write_contradictions(contradictions)

    # Persist an updated context pack version noting the new table.
    pack = read_context()
    note = f"\n\n## Run update — {profile.spec_id}\n- New table: `{prod_table}`\n"
    if note.strip() not in pack.markdown:
        updated = pack.model_copy(
            update={
                "version": pack.version + 1,
                "markdown": pack.markdown + note,
                "table_count": pack.table_count + 1,
                "rendered_at": datetime.now(UTC),
            }
        )
        write_context(updated)

    return ContextDiff(
        new_entities=_entities_from_profile(profile),
        new_metrics=_new_metrics_from_profile(profile),
        new_tables=[prod_table],
        contradictions=contradictions,
    )
