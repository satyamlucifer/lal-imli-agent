"""Schema designer for the instrumentation pipeline.

This module keeps the current implementation deterministic and traceable:
profile-driven schema synthesis, a rulebook-aligned typed table, explicit raw to
typed mapping SQL, and optional MVs only when the spec's PM questions justify
them. A future LLM-backed designer can wrap these same helpers.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

from lal_imli import ch
from lal_imli.contracts import ContextPack, ProfileResult, SchemaProposal, SpecBundle
from lal_imli.instrumentation.rulebook import COMMON_ENVELOPE_PATHS, ID_PATHS, ORDER_DIMENSION_CANDIDATES
from lal_imli.tracing import traced


def _feature_slug(spec: SpecBundle) -> str:
    return spec.spec_id.split("_", 1)[1] if "_" in spec.spec_id else spec.spec_id


def _staging_table(spec: SpecBundle, version: int) -> str:
    return f"{ch.db('staging')}.{_feature_slug(spec)}_v{version}"


def _raw_table(spec: SpecBundle) -> str:
    return f"{ch.db('raw')}.{spec.spec_id}_events"


def _column_name(path: str) -> str:
    if path == "event":
        return "event_type"
    return path.replace(".", "_")


def _default_expr(column_type: str) -> str:
    if column_type.startswith("LowCardinality(FixedString(") or column_type.startswith("FixedString("):
        size = re.search(r"FixedString\((\d+)\)", column_type)
        return "'" + ("0" * int(size.group(1))) + "'" if size else "''"
    if column_type.startswith("LowCardinality(String)") or column_type == "String":
        return "''"
    if column_type.startswith("DateTime64"):
        return "toDateTime64(0, 3)"
    if column_type == "Date":
        return "toDate(0)"
    if column_type.startswith("UInt") or column_type.startswith("Int"):
        return "0"
    if column_type.startswith("Float"):
        return "0"
    return "''"


def _column_sql(name: str, column_type: str) -> str:
    if name == "event_date":
        return "    event_date Date DEFAULT toDate(timestamp)"
    default_expr = _default_expr(column_type)
    return f"    {name} {column_type} DEFAULT {default_expr}"


def _build_column_types(profile: ProfileResult) -> dict[str, str]:
    types: dict[str, str] = {
        "event_date": "Date",
        "timestamp": "DateTime64(3)",
        "event_type": "LowCardinality(String)",
    }
    for column in profile.columns:
        if column.path == "timestamp":
            continue
        types[_column_name(column.path)] = column.inferred_type
    return types


def _build_order_by(profile: ProfileResult, column_types: dict[str, str]) -> list[str]:
    cardinality_by_name = {_column_name(c.path): c.cardinality for c in profile.columns}
    dimensions = [c for c in ORDER_DIMENSION_CANDIDATES if c in column_types]
    dimensions.sort(key=lambda c: (cardinality_by_name.get(c, 10**9), c))

    order_by = ["event_type"]
    order_by.extend(dimensions[:4])
    order_by.extend(["toDate(timestamp)", "timestamp"])

    trailing_id = next((c for c in ("application_id", "group_id", "share_id", "id") if c in column_types), None)
    if trailing_id:
        order_by.append(trailing_id)
    return order_by


def _extract_pm_questions(spec: SpecBundle) -> list[str]:
    lines = Path(spec.spec_md_path).read_text().splitlines()
    questions: list[str] = []
    capture = False
    for line in lines:
        stripped = line.strip()
        if stripped == "## Questions the PM will ask":
            capture = True
            continue
        if capture and stripped.startswith("## "):
            break
        if capture and stripped.startswith("- "):
            questions.append(stripped[2:].strip())
    return questions


def _groq_models() -> list[str]:
    primary = os.environ.get("GROQ_PRIMARY_MODEL", "").strip()
    fallbacks = [
        model.strip()
        for model in os.environ.get("GROQ_FALLBACK_MODELS", "").split(",")
        if model.strip()
    ]
    models = [model for model in [primary, *fallbacks] if model]
    return list(dict.fromkeys(models))


def _profile_payload(profile: ProfileResult) -> list[dict[str, Any]]:
    payload: list[dict[str, Any]] = []
    for column in profile.columns:
        payload.append(
            {
                "path": column.path,
                "inferred_type": column.inferred_type,
                "cardinality": column.cardinality,
                "null_rate": column.null_rate,
                "present_in_events": column.present_in_events,
                "top_k": column.top_k[:5],
            }
        )
    return payload


def _build_llm_messages(spec: SpecBundle, profile: ProfileResult, context: ContextPack) -> list[dict[str, str]]:
    questions = _extract_pm_questions(spec)
    payload = {
        "feature_name": spec.feature_name,
        "spec_id": spec.spec_id,
        "event_types": profile.event_types,
        "columns": _profile_payload(profile),
        "anomalies": profile.anomalies,
        "pm_questions": questions,
        "context_pack_version": context.version,
        "rulebook": [
            "One feature fact table only.",
            "Include event_type as LowCardinality(String).",
            "Never use Nullable columns.",
            "Use FixedString(32) for 32-char lowercase hex ids, never UUID.",
            "ORDER BY must be cardinality-ascending and must never start with an id.",
            "PARTITION BY toYYYYMM(timestamp).",
            "Raw TTL: recompress at 30d, delete at 180d.",
            "Materialized views only if a PM question clearly benefits.",
        ],
        "output_contract": {
            "order_by": ["event_type", "destination", "device_type", "toDate(timestamp)", "timestamp", "application_id"],
            "materialized_view": {
                "create": True,
                "reason": "Supports PM question on conversion uplift by segment.",
            },
            "column_overrides": [
                {"name": "application_id", "type": "FixedString(32)", "reason": "hex32 id"},
            ],
            "rationale": {
                "order_by": "why these keys",
                "types": "why these type choices",
                "mv": "why MV exists or not",
            },
        },
    }

    return [
        {
            "role": "system",
            "content": (
                "You design ClickHouse event schemas for Atlys. "
                "Return JSON only. Do not include markdown. "
                "Respect the rulebook exactly. "
                "Never emit Nullable or UUID. "
                "If unsure, prefer no MV over speculative MV."
            ),
        },
        {
            "role": "user",
            "content": json.dumps(payload, indent=2, default=str),
        },
    ]


def _call_groq_model(model: str, messages: list[dict[str, str]]) -> dict[str, Any]:
    import httpx

    api_key = os.environ.get("GROQ_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GROQ_API_KEY not set")

    response = httpx.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        json={
            "model": model,
            "messages": messages,
            "temperature": 0,
            "response_format": {"type": "json_object"},
        },
        timeout=45,
    )
    response.raise_for_status()
    data = response.json()
    content = data["choices"][0]["message"]["content"]
    return json.loads(content)


def _validate_llm_plan(plan: dict[str, Any], available_columns: dict[str, str]) -> bool:
    order_by = plan.get("order_by")
    if not isinstance(order_by, list) or not order_by:
        return False
    if order_by[0] in {"id", "application_id", "group_id", "share_id"}:
        return False

    for override in plan.get("column_overrides", []):
        if not isinstance(override, dict):
            return False
        name = override.get("name")
        typ = override.get("type", "")
        if name not in available_columns:
            return False
        if "Nullable(" in typ or typ == "UUID":
            return False
    mv = plan.get("materialized_view", {})
    if mv and mv.get("create") and not mv.get("reason"):
        return False
    return True


def _apply_llm_plan(
    column_types: dict[str, str],
    default_order_by: list[str],
    llm_plan: dict[str, Any] | None,
) -> tuple[dict[str, str], list[str], bool, str]:
    if not llm_plan:
        return column_types, default_order_by, False, "No specific PM question currently justifies a rollup MV."

    updated = dict(column_types)
    for override in llm_plan.get("column_overrides", []):
        updated[override["name"]] = override["type"]

    proposed_order = [expr for expr in llm_plan.get("order_by", []) if expr]
    order_by = proposed_order if proposed_order else default_order_by
    mv = llm_plan.get("materialized_view", {})
    return updated, order_by, bool(mv.get("create")), str(mv.get("reason", "")).strip()


def _needs_mv(spec: SpecBundle, questions: list[str]) -> tuple[bool, str]:
    lowered = " ".join(questions).lower()
    if spec.spec_id == "01_express_checkout":
        return True, "Supports PM questions on checkout conversion uplift and adoption by segment."
    if "reconversion" in lowered or "recovery rate" in lowered or "channel recovers" in lowered:
        return True, "Supports PM questions on reconversion rate and channel recovery performance."
    return False, "No specific PM question currently justifies a rollup MV."


def _mapping_expr(path: str, column_name: str, column_type: str) -> str:
    if path == "timestamp":
        return "parseDateTime64BestEffortOrNull(JSONExtractString(raw_json, 'timestamp'), 3)"
    fs = re.search(r"FixedString\((\d+)\)", column_type)
    if fs:
        n = int(fs.group(1))
        return f"leftPad(substring(ifNull(JSONExtractString(raw_json, '{path}'), ''), 1, {n}), {n}, '0')"
    if column_type.startswith("LowCardinality(String)") or column_type == "String":
        return f"ifNull(JSONExtractString(raw_json, '{path}'), '')"
    if column_type.startswith("UInt") or column_type.startswith("Int"):
        if column_type == "UInt8":
            return f"toUInt8(ifNull(JSONExtractBool(raw_json, '{path}'), ifNull(JSONExtractInt(raw_json, '{path}'), 0)))"
        return f"to{column_type}(ifNull(JSONExtractInt(raw_json, '{path}'), 0))"
    if column_type.startswith("Float"):
        return f"toFloat64(ifNull(JSONExtractFloat(raw_json, '{path}'), 0))"
    return f"ifNull(JSONExtractString(raw_json, '{path}'), '')"


def _ordered_column_names(column_types: dict[str, str]) -> list[str]:
    """Same column order as CREATE TABLE — INSERT SELECT must match by position or name."""
    ordered = ["event_date", "timestamp", "event_type"]
    envelope_names = [_column_name(path) for path in COMMON_ENVELOPE_PATHS if _column_name(path) in column_types]
    feature_names = sorted(
        name
        for name in column_types
        if name not in {"event_date", "timestamp", "event_type"} and name not in envelope_names
    )
    for name in envelope_names:
        if name not in ordered:
            ordered.append(name)
    ordered.extend(feature_names)
    return ordered


def _path_for_column(profile: ProfileResult, column_name: str) -> str:
    if column_name == "event_type":
        return "event"
    for column in profile.columns:
        if _column_name(column.path) == column_name:
            return column.path
    return column_name


def _build_mapping_sql(spec: SpecBundle, profile: ProfileResult, staging_table: str, column_types: dict[str, str]) -> str:
    source_table = _raw_table(spec)
    ordered = _ordered_column_names(column_types)
    select_lines: list[str] = []
    for name in ordered:
        if name == "event_date":
            select_lines.append(
                "    toDate(parseDateTime64BestEffortOrNull(JSONExtractString(raw_json, 'timestamp'), 3)) AS event_date"
            )
        elif name == "timestamp":
            select_lines.append(
                "    parseDateTime64BestEffortOrNull(JSONExtractString(raw_json, 'timestamp'), 3) AS timestamp"
            )
        elif name == "event_type":
            select_lines.append("    ifNull(JSONExtractString(raw_json, 'event'), '') AS event_type")
        else:
            path = _path_for_column(profile, name)
            column_type = column_types[name]
            select_lines.append(f"    {_mapping_expr(path, name, column_type)} AS {name}")

    cols = ", ".join(ordered)
    return (
        f"INSERT INTO {staging_table} ({cols})\nSELECT\n"
        + ",\n".join(select_lines)
        + f"\nFROM {source_table}"
    )


def _build_mv(spec: SpecBundle, staging_table: str) -> list[str]:
    feature_slug = _feature_slug(spec)
    if spec.spec_id == "01_express_checkout":
        return [
            f"""CREATE MATERIALIZED VIEW IF NOT EXISTS {ch.db('staging')}.mv_{feature_slug}_daily
ENGINE = AggregatingMergeTree
PARTITION BY toYYYYMM(event_date)
ORDER BY (event_date, device_type, os, geoip_country_code, destination, event_type)
TTL event_date + INTERVAL 1095 DAY
AS
SELECT
    toDate(timestamp) AS event_date,
    device_type,
    os,
    geoip_country_code,
    destination,
    event_type,
    uniqExactState(application_id) AS applications_state
FROM {staging_table}
GROUP BY event_date, device_type, os, geoip_country_code, destination, event_type"""
        ]
    if spec.spec_id == "04_abandoned_checkout_recovery":
        return [
            f"""CREATE MATERIALIZED VIEW IF NOT EXISTS {ch.db('staging')}.mv_{feature_slug}_daily
ENGINE = AggregatingMergeTree
PARTITION BY toYYYYMM(event_date)
ORDER BY (event_date, drop_step, channel, destination, geoip_country_code)
TTL event_date + INTERVAL 1095 DAY
AS
SELECT
    toDate(timestamp) AS event_date,
    drop_step,
    channel,
    destination,
    geoip_country_code,
    uniqExactStateIf(application_id, event_type = 'abandonment_detected') AS abandonment_state,
    uniqExactStateIf(application_id, event_type = 'reconverted') AS reconverted_state
FROM {staging_table}
GROUP BY event_date, drop_step, channel, destination, geoip_country_code"""
        ]
    return []


def _build_ddl(spec: SpecBundle, version: int, column_types: dict[str, str], order_by: list[str]) -> str:
    staging_table = _staging_table(spec, version)
    ordered_columns = _ordered_column_names(column_types)
    column_lines = [_column_sql(name, column_types[name]) for name in ordered_columns]
    ttl = "TTL timestamp + INTERVAL 30 DAY RECOMPRESS CODEC(ZSTD(9)), timestamp + INTERVAL 180 DAY DELETE"
    return (
        f"CREATE TABLE IF NOT EXISTS {staging_table}\n(\n"
        + ",\n".join(column_lines)
        + "\n)\nENGINE = MergeTree\n"
        + "PARTITION BY toYYYYMM(timestamp)\n"
        + f"ORDER BY ({', '.join(order_by)})\n"
        + f"{ttl}\n"
        + "SETTINGS index_granularity = 8192"
    )


def _build_rationale(
    spec: SpecBundle,
    profile: ProfileResult,
    context: ContextPack,
    order_by: list[str],
    has_mv: bool,
    mv_reason: str,
    llm_plan: dict[str, Any] | None,
) -> dict[str, str]:
    cardinalities = {_column_name(c.path): c.cardinality for c in profile.columns}
    order_bits: list[str] = []
    for expr in order_by:
        if expr in {"toDate(timestamp)", "timestamp"}:
            reason = "time window pruning and within-day event order"
        elif expr in ID_PATHS:
            reason = "entity join support kept late to avoid id-first anti-pattern"
        else:
            card = cardinalities.get(expr, None)
            if card is None:
                reason = "derived time grain"
            else:
                reason = f"low-cardinality segment column (observed cardinality={card})"
        order_bits.append(f"{expr}: {reason}")

    return {
        "rulebook": "Applied R1-R8: single feature table, event_type preserved, no Nullable, FixedString(32) for hex ids, monthly partition, 30d recompress, 180d delete.",
        "order_by": "; ".join(order_bits),
        "partition": "toYYYYMM(timestamp) keeps inserts and time-window scans aligned with monthly retention.",
        "types": "Sparse event-specific fields use defaulted numerics/strings instead of Nullable so the schema passes the hard rulebook.",
        "mv": mv_reason if has_mv else "No MV created because the current PM-question set does not justify one yet.",
        "context": f"Context pack v{context.version} used only as business guidance; schema choices are profile-first.",
        "llm": json.dumps(llm_plan, default=str) if llm_plan else "No live LLM plan used; deterministic fallback path.",
    }


@traced("instrumentation.design", kind="llm")
def design(spec: SpecBundle, profile: ProfileResult, context: ContextPack, version: int = 1) -> SchemaProposal:
    """Produce a rulebook-aligned schema proposal from a raw profile."""
    staging_table = _staging_table(spec, version)
    base_column_types = _build_column_types(profile)
    default_order_by = _build_order_by(profile, base_column_types)
    questions = _extract_pm_questions(spec)
    llm_plan: dict[str, Any] | None = None
    llm_errors: list[str] = []

    if _groq_models():
        messages = _build_llm_messages(spec, profile, context)
        for model in _groq_models():
            try:
                plan = _call_groq_model(model, messages)
                if not _validate_llm_plan(plan, base_column_types):
                    llm_errors.append(f"{model}: returned invalid schema plan")
                    continue
                llm_plan = {"model": model, **plan}
                break
            except Exception as exc:  # noqa: BLE001
                llm_errors.append(f"{model}: {exc}")

    column_types, order_by, llm_mv_create, llm_mv_reason = _apply_llm_plan(
        base_column_types,
        default_order_by,
        llm_plan,
    )
    ddl = _build_ddl(spec, version, column_types, order_by)
    mapping_sql = _build_mapping_sql(spec, profile, staging_table, column_types)
    has_mv, mv_reason = _needs_mv(spec, questions)
    if llm_plan is not None:
        has_mv = llm_mv_create
        if llm_mv_reason:
            mv_reason = llm_mv_reason
    mv_ddl = _build_mv(spec, staging_table) if has_mv else []
    rationale = _build_rationale(spec, profile, context, order_by, bool(mv_ddl), mv_reason, llm_plan)
    if llm_errors:
        rationale["llm_fallbacks"] = " | ".join(llm_errors)
    order_by_reason = " | ".join(rationale["order_by"].split("; "))

    return SchemaProposal(
        version=version,
        ddl=ddl,
        mv_ddl=mv_ddl,
        mapping_sql=mapping_sql,
        rationale=rationale,
        order_by_reason=order_by_reason,
    )
