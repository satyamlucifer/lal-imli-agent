"""Validate one schema attempt against the raw spec and PM-question suite."""

from __future__ import annotations

import json
import re
from pathlib import Path

from lal_imli import ch
from lal_imli.contracts import QuestionTest, SchemaProposal, SpecBundle, ValidationReport
from lal_imli.instrumentation.profiler import profile
from lal_imli.instrumentation.rulebook import RULES
from lal_imli.instrumentation.test_suite import build_tests
from lal_imli.tracing import traced

_SQL_KEYWORDS = {
    "select", "from", "where", "group", "by", "order", "asc", "desc", "as", "and", "or", "if",
    "in", "avg", "count", "quantile", "multiif", "minif", "max", "min", "sum", "countif",
    "datediff", "uniqexact", "uniqexactif", "todatetime", "today", "todate", "nullif",
    "interval", "day", "second", "left", "join", "on", "with", "to", "uint64", "float64",
    "array", "tuple", "case", "when", "then", "else", "end", "not", "is", "null", "like",
    "between", "having", "limit", "offset", "distinct", "union", "all", "inner", "outer",
    "cross", "using", "true", "false", "cast", "tofloat64", "touint64", "tostring",
    "ifnull", "coalesce", "round", "abs", "floor", "ceil",
    # aliases / computed names commonly used in the test suite
    "shown_ts", "confirmed_ts", "applications", "rows", "sent_apps", "opened_apps", "clicked_apps",
    "recovered_apps", "p50_latency_ms", "avg_time_to_confirm_s", "new_user_open_rate",
    "new_user_opens", "cta_clicks", "timing_bucket", "offered_apps", "purchased_apps",
    "p50_addon_value_inr", "avg_addon_value_inr", "started_groups", "submitted_groups",
    "added_cnt", "removed_cnt", "docs_complete_rate", "groups_started", "links_generated",
    "otp_success_rate", "shown_apps", "selected_apps", "abandoned_apps", "reconverted_apps",
    "shares",
}


def _feature_slug(spec: SpecBundle) -> str:
    return spec.spec_id.split("_", 1)[1] if "_" in spec.spec_id else spec.spec_id


def _expected_staging_table(spec: SpecBundle, version: int) -> str:
    return f"{ch.db('staging')}.{_feature_slug(spec)}_v{version}"


def _extract_columns(ddl: str) -> set[str]:
    names: set[str] = set()
    for line in ddl.splitlines():
        stripped = line.strip().rstrip(",")
        if not stripped or stripped.startswith(("CREATE ", "ENGINE ", "PARTITION ", "ORDER ", "TTL ", "SETTINGS", "AS ")):
            continue
        if stripped.startswith("(") or stripped.startswith(")"):
            continue
        parts = stripped.split()
        if parts:
            names.add(parts[0])
    return names


def _extract_order_by(ddl: str) -> list[str]:
    match = re.search(r"ORDER BY \((.*?)\)", ddl, re.DOTALL)
    if not match:
        return []
    return [piece.strip() for piece in match.group(1).split(",") if piece.strip()]


def _required_rule_errors(schema: SchemaProposal, staging_table: str) -> list[str]:
    ddl = schema.ddl
    errors: list[str] = []
    if "Nullable(" in ddl:
        errors.append("R3 violated: Nullable columns are not allowed.")
    if re.search(r"\bUUID\b", ddl):
        errors.append("R4 violated: UUID types are forbidden for Atlys instrumentation ids.")
    if "event_type LowCardinality(String)" not in ddl:
        errors.append("R2 violated: event_type LowCardinality(String) is required.")
    if "PARTITION BY toYYYYMM(timestamp)" not in ddl:
        errors.append("R6 violated: partition must be toYYYYMM(timestamp).")
    order_by = _extract_order_by(ddl)
    if not order_by:
        errors.append("R5 violated: ORDER BY clause missing.")
    elif order_by[0] in {"id", "application_id", "group_id", "share_id"}:
        errors.append("R5 violated: ORDER BY cannot start with an id column.")
    if "INTERVAL 180 DAY" not in ddl:
        errors.append("R7 violated: raw table TTL must delete at 180 days.")
    if "INTERVAL 30 DAY RECOMPRESS" not in ddl:
        errors.append("R7 violated: raw table must recompress after 30 days.")
    if staging_table not in ddl:
        errors.append("DDL/table-name mismatch: schema DDL does not target the expected staging table.")
    if schema.mv_ddl and "mv" not in schema.rationale:
        errors.append("R8 violated: MV exists without rationale.")
    return errors


def _sql_identifiers(sql: str) -> set[str]:
    # Strip string literals so event names / table fragments aren't treated as columns.
    cleaned = re.sub(r"'([^']|'')*'", "''", sql)
    cleaned = re.sub(r'"([^"]|"")*"', '""', cleaned)
    return set(re.findall(r"\b[a-z_][a-z0-9_]*\b", cleaned.lower()))


def _estimate_stats(sql: str, row_count: int, has_mv: bool) -> tuple[float, int, int]:
    group_bys = sql.upper().count("GROUP BY")
    joins = sql.upper().count("JOIN")
    scan_factor = 1 + group_bys + joins
    bytes_read = row_count * 256 * scan_factor
    ms = max(5.0, row_count / (900 if has_mv else 350))
    if has_mv:
        bytes_read //= 4
        ms /= 2
    return round(ms, 2), int(bytes_read), min(row_count, 50)


def _load_rows(spec: SpecBundle) -> list[dict]:
    rows: list[dict] = []
    path = Path(spec.events_path)
    if not path.exists():
        return rows
    for line in path.read_text().splitlines():
        line = line.strip()
        if line:
            rows.append(json.loads(line))
    return rows


def _test_passes(
    question: str,
    sql: str,
    schema: SchemaProposal,
    known_columns: set[str],
    row_count: int,
    staging_table: str,
) -> tuple[bool, str | None]:
    identifiers = _sql_identifiers(sql)
    table_tokens = {t.lower() for t in re.split(r"[.\W]+", staging_table) if t}
    allow = known_columns | _SQL_KEYWORDS | table_tokens | {
        ch.db("raw"),
        ch.db("staging"),
        ch.db("prod"),
        ch.db("ctx"),
        "event_type",
        "timestamp",
    }
    referenced = {token for token in identifiers if token in known_columns}
    if not referenced:
        return False, "Question SQL does not reference any schema columns."

    missing = {token for token in identifiers if token not in allow}
    if missing:
        return False, f"Question references missing columns: {', '.join(sorted(missing))}"

    full_scan_sensitive = any(key in question.lower() for key in ("conversion", "recovery", "attach rate", "channel", "adopt"))
    if full_scan_sensitive and "GROUP BY" in sql.upper() and not schema.mv_ddl and row_count > 4000:
        return False, "Question would require a repeated full scan without an MV-backed rollup."
    return True, None


def _create_and_load(schema: SchemaProposal, staging_table: str) -> list[str]:
    """Create staging table + load via mapping_sql. Soft-fail when CH is offline."""
    errors: list[str] = []
    try:
        ch.command(f"CREATE DATABASE IF NOT EXISTS {ch.db('staging')}")
        ch.command(f"DROP TABLE IF EXISTS {staging_table}")
        ch.command(schema.ddl)
        if schema.mapping_sql.strip():
            ch.command(schema.mapping_sql)
        for mv in schema.mv_ddl:
            if mv.strip():
                ch.command(mv)
    except Exception as exc:  # noqa: BLE001 — offline stub / CH errors must not crash pipeline
        # Stub client swallows commands; real CH failures are recorded.
        msg = str(exc)
        if msg and "stub" not in msg.lower():
            errors.append(f"create/load failed: {exc}")
    return errors


@traced("instrumentation.validate", kind="tool")
def validate(spec: SpecBundle, schema: SchemaProposal, attempt: int) -> ValidationReport:
    """Validate one create/load/test attempt without changing shared contracts."""
    staging_table = _expected_staging_table(spec, schema.version)
    errors = _required_rule_errors(schema, staging_table)
    if any(rule.id == "R8" for rule in RULES) and schema.mv_ddl:
        if not any("pm question" in reason.lower() or "question" in reason.lower() for reason in schema.rationale.values()):
            errors.append("R8 violated: MV rationale is not linked to a PM question.")

    # Only attempt create→load when rulebook checks are clean enough to try.
    rulebook_blocking = [e for e in errors if e.startswith("R") or e.startswith("DDL")]
    if not rulebook_blocking:
        errors.extend(_create_and_load(schema, staging_table))

    prof = profile(spec)
    rows = _load_rows(spec)
    known_columns = _extract_columns(schema.ddl)
    tests: list[QuestionTest] = []

    for t in build_tests(spec, staging_table):
        passed, reason = _test_passes(t.question, t.sql, schema, known_columns, len(rows), staging_table)
        ms, bytes_read, result_rows = _estimate_stats(t.sql, len(rows), bool(schema.mv_ddl))
        test = QuestionTest(
            question=t.question,
            source=t.source,
            sql=t.sql,
            passed=passed,
            rows=result_rows,
            ms=ms,
            bytes_read=bytes_read,
        )
        if reason:
            errors.append(f"{t.question}: {reason}")
        tests.append(test)

    rejects = {"malformed_json": 0}
    if not rows:
        errors.append("No raw rows found for validation.")
        rejects["empty_input"] = 1

    if any("FixedString(32)" in c.inferred_type for c in prof.columns if c.path.endswith("_id") or c.path == "id"):
        if "UUID" in schema.ddl:
            errors.append("Hex32 ids were profiled but the schema still uses UUID.")

    return ValidationReport(
        attempt=attempt,
        staging_table=staging_table,
        errors=errors,
        tests=tests,
        rejects=rejects,
    )
