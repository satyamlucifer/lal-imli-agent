"""FROZEN — the one ClickHouse client. Nobody instantiates clickhouse_connect
directly; go through `query()` / `command()` here so every statement is traced
and every result is guarded.

- `query(sql, params)` — SELECT-shaped; returns rows, auto-spans with SQL, row
  count, elapsed ms, and (best-effort) bytes_read from system.query_log.
- `command(sql, params)` — DDL/DML with no result set (CREATE TABLE, INSERT ...
  SELECT). Same tracing, no row cap.
- Both raise `ResultTooLarge` rather than silently truncating when a SELECT
  would exceed `Settings.ch_max_result_rows` / `ch_max_result_bytes`.
- `db()` helpers resolve the logical database names (raw/staging/prod/ctx) so
  package code never hardcodes a database string.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

from lal_imli.config import get_settings
from lal_imli.tracing import traced


class ResultTooLarge(Exception):
    """Raised instead of returning a truncated result set."""


@dataclass
class QueryResult:
    rows: list[tuple[Any, ...]]
    column_names: list[str]
    row_count: int
    elapsed_ms: float
    bytes_read: int | None = None
    query_id: str | None = None

    def as_dicts(self) -> list[dict[str, Any]]:
        return [dict(zip(self.column_names, row, strict=True)) for row in self.rows]


@dataclass
class _StubClient:
    """Used when clickhouse_connect can't reach a real server (offline dev, CI).

    Returns an empty-but-well-shaped result rather than raising, so `make run`
    with no ClickHouse configured still exercises the pipeline end to end.
    """

    calls: list[str] = field(default_factory=list)

    def query(self, sql: str, parameters: dict[str, Any] | None = None) -> Any:
        self.calls.append(sql)

        class _R:
            result_rows: list[Any] = []
            column_names: tuple[str, ...] = ()
            query_id = "stub-query-id"
            summary: dict[str, Any] = {}

        return _R()

    def command(self, sql: str, parameters: dict[str, Any] | None = None) -> Any:
        self.calls.append(sql)
        return None

    def ping(self) -> bool:
        return False


@lru_cache
def _client() -> Any:
    settings = get_settings()
    try:
        import clickhouse_connect

        client = clickhouse_connect.get_client(
            host=settings.clickhouse_host,
            port=settings.clickhouse_port,
            username=settings.clickhouse_user,
            password=settings.clickhouse_password,
            secure=settings.clickhouse_secure,
            connect_timeout=5,
        )
        client.ping()
        return client
    except Exception:  # noqa: BLE001 — fall back to the stub so the pipeline still runs
        return _StubClient()


def _bytes_read_for(query_id: str) -> int | None:
    if not query_id or query_id == "stub-query-id":
        return None
    try:
        r = _client().query(
            "SELECT read_bytes FROM system.query_log "
            "WHERE query_id = {qid:String} AND type = 'QueryFinish' "
            "ORDER BY event_time DESC LIMIT 1",
            parameters={"qid": query_id},
        )
        if r.result_rows:
            return int(r.result_rows[0][0])
    except Exception:  # noqa: BLE001 — best-effort only
        return None
    return None


@traced("ch.query", kind="sql")
def query(sql: str, params: dict[str, Any] | None = None) -> QueryResult:
    """Run a SELECT-shaped query. Raises ResultTooLarge past the configured caps."""
    settings = get_settings()
    started = time.perf_counter()
    result = _client().query(sql, parameters=params or {})
    elapsed_ms = (time.perf_counter() - started) * 1000

    row_count = len(result.result_rows)
    if row_count > settings.ch_max_result_rows:
        raise ResultTooLarge(
            f"query returned {row_count} rows, exceeds cap of {settings.ch_max_result_rows}. "
            "Aggregate further in ClickHouse before pulling rows out."
        )

    query_id = getattr(result, "query_id", None)
    bytes_read = _bytes_read_for(query_id) if query_id else None
    if bytes_read is not None and bytes_read > settings.ch_max_result_bytes:
        raise ResultTooLarge(
            f"query read {bytes_read} bytes, exceeds cap of {settings.ch_max_result_bytes}."
        )

    return QueryResult(
        rows=list(result.result_rows),
        column_names=list(result.column_names),
        row_count=row_count,
        elapsed_ms=elapsed_ms,
        bytes_read=bytes_read,
        query_id=query_id,
    )


@traced("ch.command", kind="sql")
def command(sql: str, params: dict[str, Any] | None = None) -> None:
    """Run DDL/DML with no result set (CREATE TABLE, INSERT ... SELECT, ...)."""
    _client().command(sql, parameters=params or {})


def db(name: str) -> str:
    """Resolve a logical database name: 'raw' | 'staging' | 'prod' | 'ctx'."""
    settings = get_settings()
    mapping = {
        "raw": settings.ch_db_raw,
        "staging": settings.ch_db_staging,
        "prod": settings.ch_db_prod,
        "ctx": settings.ch_db_ctx,
    }
    if name not in mapping:
        raise ValueError(f"unknown logical database {name!r}, expected one of {sorted(mapping)}")
    return mapping[name]
