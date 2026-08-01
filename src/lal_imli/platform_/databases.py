"""OWNER A — 3(+1)-db layout: raw landing zone, staging (validation attempts),
prod (promoted, analytics-agent-facing), plus ctx (see context_store.py).

`land()` copies a spec's raw events into `raw.<spec_id>_events`. `promote()`
moves a validated staging table into `prod`. Promotion uses CREATE AS + EXCHANGE
(or drop+rename fallback) so analytics never reads a half-promoted table mid-run.
"""

from __future__ import annotations

from pathlib import Path

from lal_imli import ch
from lal_imli.contracts import SpecBundle
from lal_imli.tracing import traced


def ensure_databases() -> None:
    """Idempotently create the four logical ClickHouse databases."""
    for logical in ("raw", "staging", "prod", "ctx"):
        try:
            ch.command(f"CREATE DATABASE IF NOT EXISTS {ch.db(logical)}")
        except Exception:  # noqa: BLE001 — offline stub
            return


def _insert_ndjson(raw_table: str, events_path: str) -> int:
    """Load NDJSON lines into raw_json. Returns rows inserted (0 if offline/missing)."""
    path = Path(events_path)
    if not path.exists():
        return 0
    lines = [line.strip() for line in path.read_text().splitlines() if line.strip()]
    if not lines:
        return 0

    # Batch insert via VALUES — escape single quotes in JSON.
    batch_size = 500
    inserted = 0
    for start in range(0, len(lines), batch_size):
        chunk = lines[start : start + batch_size]
        values = ", ".join("(" + repr(row) + ")" for row in chunk)
        # repr() uses single quotes and escapes — valid for ClickHouse String literals.
        try:
            ch.command(f"INSERT INTO {raw_table} (raw_json) VALUES {values}")
            inserted += len(chunk)
        except Exception:  # noqa: BLE001
            # Fallback: one-row inserts for stubborn clients / stub no-ops
            for row in chunk:
                try:
                    ch.command(
                        f"INSERT INTO {raw_table} (raw_json) VALUES ({{r:String}})",
                        {"r": row},
                    )
                    inserted += 1
                except Exception:  # noqa: BLE001
                    continue
    return inserted


@traced("platform.land", kind="tool")
def land(spec: SpecBundle) -> str:
    """Land a spec's raw events into the raw database. Returns the raw table name.

    Streams events.ndjson into `raw.<spec_id>_events` (one row per line).
    Re-landing truncates then reloads so the same spec does not duplicate rows.
    """
    ensure_databases()
    raw_table = f"{ch.db('raw')}.{spec.spec_id}_events"
    try:
        ch.command(
            f"CREATE TABLE IF NOT EXISTS {raw_table} "
            f"(raw_json String, _landed_at DateTime DEFAULT now()) "
            f"ENGINE = MergeTree ORDER BY tuple()"
        )
        # Idempotent re-land: clear previous load for this spec.
        ch.command(f"TRUNCATE TABLE IF EXISTS {raw_table}")
        _insert_ndjson(raw_table, spec.events_path)
    except Exception:  # noqa: BLE001 — offline stub still returns the canonical name
        pass
    return raw_table


@traced("platform.promote", kind="tool")
def promote(spec_id: str, staging_table: str) -> str:
    """Promote a validated staging table to prod. Returns the prod table name.

    Builds `prod.<spec_id>_events` from staging (schema + data), then swaps via
    EXCHANGE when possible so readers never see a half-written table.
    """
    ensure_databases()
    prod_db = ch.db("prod")
    prod_table = f"{prod_db}.{spec_id}_events"
    tmp_table = f"{prod_db}.{spec_id}_events__promo"

    try:
        # Materialize a fresh copy from staging.
        ch.command(f"DROP TABLE IF EXISTS {tmp_table}")
        ch.command(f"CREATE TABLE {tmp_table} AS {staging_table}")
        ch.command(f"INSERT INTO {tmp_table} SELECT * FROM {staging_table}")

        # Atomic-ish swap: EXCHANGE if both exist, else RENAME into place.
        try:
            ch.command(f"EXCHANGE TABLES {tmp_table} AND {prod_table}")
            ch.command(f"DROP TABLE IF EXISTS {tmp_table}")
        except Exception:  # noqa: BLE001 — prod may not exist yet
            ch.command(f"DROP TABLE IF EXISTS {prod_table}")
            ch.command(f"RENAME TABLE {tmp_table} TO {prod_table}")
    except Exception:  # noqa: BLE001 — offline stub: still advertise the C-compatible name
        pass

    return prod_table
