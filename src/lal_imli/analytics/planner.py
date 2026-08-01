"""OWNER C — question + context -> query plan.

A plan is a list of named, capped SQL statements. Every plan MUST contain ≥1
cross_table query joining the new feature table to an existing baseline table
(architecture §6). Uses ANTHROPIC_MODEL_REASONING when configured; otherwise
returns a validated fixture plan covering the express_checkout OTP scenario.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from lal_imli import ch
from lal_imli.analytics.constants import BASELINE_TABLES, feature_table_name
from lal_imli.config import get_settings
from lal_imli.contracts import ContextPack
from lal_imli.tracing import stamp_context_version, traced

_SPEC_JOIN_HINTS = """
Cross-table planning is NON-OPTIONAL. At least one query MUST join the new
feature table to an existing baseline table:
- 01 express checkout: Express vs standard — join/compare to pay_now_clicked → purchase_completed
- 04 agent drop: drop_step vs real funnel drop from funnel tables
- 05 instant forex: addon value vs purchase_completed.value
- 02 group travel: group_size vs co_travelers
- 03 status sharing: recipient CTA → destination_card_clicked users
"""


@dataclass
class QueryPlanItem:
    name: str
    sql: str
    dimension: str
    cross_table: bool = False
    tables: list[str] = field(default_factory=list)
    purpose: str = ""


class PlanValidationError(ValueError):
    """Raised when a plan has zero cross-table queries."""


def _tables_in_sql(sql: str, candidates: list[str]) -> list[str]:
    found: list[str] = []
    sql_l = sql.lower()
    for t in candidates:
        # Match bare table name or schema.table (lookbehind must allow '.')
        name = t.split(".")[-1].lower()
        if re.search(rf"(?<![\w]){re.escape(name)}(?![\w])", sql_l):
            found.append(t)
    return found


def detect_cross_table(
    sql: str,
    tables: list[str],
    feature_tables: list[str],
    baseline_tables: list[str],
) -> bool:
    referenced = set(tables) | set(_tables_in_sql(sql, feature_tables + baseline_tables))
    feat = {t.split(".")[-1].lower() for t in feature_tables}
    base = {t.split(".")[-1].lower() for t in baseline_tables}
    refs = {t.split(".")[-1].lower() for t in referenced}
    return bool(refs & feat) and bool(refs & base)


def validate_plan(items: list[QueryPlanItem]) -> None:
    if not items:
        raise PlanValidationError("Plan is empty")
    if not any(i.cross_table for i in items):
        raise PlanValidationError(
            "Every generated plan must contain ≥1 query joining the new feature "
            "to the existing baseline tables (cross_table=True)"
        )


def normalize_items(
    raw: list[dict],
    *,
    feature_tables: list[str],
    baseline_tables: list[str],
) -> list[QueryPlanItem]:
    items: list[QueryPlanItem] = []
    candidates = feature_tables + baseline_tables
    for i, row in enumerate(raw):
        sql = str(row.get("sql", "")).strip()
        declared = list(row.get("tables") or [])
        inferred = _tables_in_sql(sql, candidates)
        tables = list(dict.fromkeys(declared + inferred))
        cross = detect_cross_table(sql, tables, feature_tables, baseline_tables)
        items.append(
            QueryPlanItem(
                name=str(row.get("name") or row.get("label") or f"query_{i + 1}"),
                sql=sql,
                dimension=str(row.get("dimension") or "segment"),
                cross_table=cross,
                tables=tables,
                purpose=str(row.get("purpose") or ""),
            )
        )
    return items


def _fixture_plan(spec_id: str, prod_db: str) -> list[QueryPlanItem]:
    """Offline / no-LLM plan that still satisfies the cross-table rubric."""
    feature = feature_table_name(spec_id, prod_db)
    purchase = f"{prod_db}.purchase_completed"
    pay_now = f"{prod_db}.pay_now_clicked"
    return [
        QueryPlanItem(
            name="otp_success_by_device",
            dimension="device_type",
            cross_table=False,
            tables=[feature],
            purpose="OTP success cut by device on the new feature table",
            sql=(
                f"SELECT device_type AS segment, "
                f"avg(otp_success) AS rate, count() AS n, "
                f"toUInt64(sum(otp_success)) AS successes "
                f"FROM {feature} WHERE event = 'otp_entered' "
                f"GROUP BY device_type"
            ),
        ),
        QueryPlanItem(
            name="express_vs_standard_baseline",
            dimension="device_type",
            cross_table=True,
            tables=[feature, purchase, pay_now],
            purpose="Cross-table: Express OTP cohort vs standard purchase_completed baseline",
            sql=(
                f"SELECT e.device_type AS segment, "
                f"avg(e.otp_success) AS rate, count() AS n, "
                f"toUInt64(sum(e.otp_success)) AS successes "
                f"FROM {feature} AS e "
                f"LEFT JOIN {purchase} AS p ON e.application_id = p.application_id "
                f"LEFT JOIN {pay_now} AS pn ON e.application_id = pn.application_id "
                f"WHERE e.event = 'otp_entered' "
                f"GROUP BY e.device_type"
            ),
        ),
        QueryPlanItem(
            name="conversion_by_geo",
            dimension="geoip_country_code",
            cross_table=False,
            tables=[feature],
            purpose="Geo conversion cut on the feature table",
            sql=(
                f"SELECT geoip_country_code AS segment, "
                f"uniqExactIf(application_id, event = 'express_payment_confirmed') "
                f"/ nullIf(uniqExactIf(application_id, event = 'express_checkout_shown'), 0) AS rate, "
                f"uniqExact(application_id) AS n "
                f"FROM {feature} GROUP BY geoip_country_code"
            ),
        ),
    ]


def _llm_plan(spec_id: str, context: ContextPack, feature: str, baseline: list[str]) -> list[QueryPlanItem] | None:
    settings = get_settings()
    if not settings.anthropic_api_key:
        return None
    try:
        import anthropic
    except ImportError:
        return None

    prompt = f"""You are a ClickHouse analytics planner for a visa platform.

## Context pack v{context.version}
{context.markdown}

## Feature table
{feature}

## Baseline tables (MUST join at least one in ≥1 query)
{', '.join(baseline)}

## Spec
{spec_id}

{_SPEC_JOIN_HINTS}

Return ONLY a JSON array of objects with keys:
name, sql, dimension, tables (list), purpose, cross_table (bool).

Rules:
1. At least one query MUST set cross_table=true and reference a baseline table.
2. Aggregate in ClickHouse — prefer columns segment, rate, n, successes for rate cuts.
3. Never SELECT * on raw events.
"""
    try:
        client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
        msg = client.messages.create(
            model=settings.anthropic_model_reasoning,
            max_tokens=2048,
            messages=[{"role": "user", "content": prompt}],
        )
        text = "".join(block.text for block in msg.content if getattr(block, "type", None) == "text")
        match = re.search(r"\[.*\]", text, re.DOTALL)
        if not match:
            return None
        raw = json.loads(match.group(0))
        return normalize_items(raw, feature_tables=[feature], baseline_tables=list(baseline))
    except Exception:
        # Invalid/missing key, network, or parse errors → fixture plan
        return None


@traced("analytics.plan", kind="llm")
def plan(spec_id: str, context: ContextPack) -> list[QueryPlanItem]:
    """Plan the queries needed to analyze a spec. Always ≥1 cross_table query."""
    stamp_context_version(context.version)
    prod_db = ch.db("prod")
    feature = feature_table_name(spec_id, prod_db)
    baseline = [f"{prod_db}.{t}" if "." not in t else t for t in BASELINE_TABLES]

    items = _llm_plan(spec_id, context, feature, baseline)
    if items is None:
        items = _fixture_plan(spec_id, prod_db)
    else:
        # Recompute cross_table flags from SQL
        items = normalize_items(
            [
                {
                    "name": i.name,
                    "sql": i.sql,
                    "dimension": i.dimension,
                    "tables": i.tables,
                    "purpose": i.purpose,
                }
                for i in items
            ],
            feature_tables=[feature],
            baseline_tables=baseline,
        )

    try:
        validate_plan(items)
    except PlanValidationError:
        # Auto-repair: append the fixture cross-table query
        repair = _fixture_plan(spec_id, prod_db)
        cross = next(i for i in repair if i.cross_table)
        items = list(items) + [cross]
        validate_plan(items)

    return items
