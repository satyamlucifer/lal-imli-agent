"""OWNER A — 3(+1)-db layout: raw landing zone, staging (validation attempts),
prod (promoted, analytics-agent-facing), plus ctx (see context_store.py).

`land()` copies a spec's raw events into `raw.<spec_id>_events`. `promote()`
moves a validated staging table into `prod`. Real implementation should make
promotion atomic (RENAME/EXCHANGE, not DROP+CREATE) so the analytics agent
never sees a half-promoted table mid-run.
"""

from __future__ import annotations

from lal_imli import ch
from lal_imli.contracts import SpecBundle
from lal_imli.tracing import traced


# STUB — OWNER A replaces this
@traced("platform.land", kind="tool")
def land(spec: SpecBundle) -> str:
    """Land a spec's raw events into the raw database. Returns the raw table name.

    Real version: stream events.ndjson into `raw.<spec_id>_events` (one row per
    line, JSON column or JSONExtract-friendly String), idempotently (re-landing
    the same spec should not duplicate rows).
    """
    raw_table = f"{ch.db('raw')}.{spec.spec_id}_events"
    ch.command(
        f"CREATE TABLE IF NOT EXISTS {raw_table} (raw_json String, _landed_at DateTime DEFAULT now()) "
        "ENGINE = MergeTree ORDER BY tuple()"
    )
    return raw_table


# STUB — OWNER A replaces this
@traced("platform.promote", kind="tool")
def promote(spec_id: str, staging_table: str) -> str:
    """Promote a validated staging table to prod. Returns the prod table name.

    Real version: EXCHANGE TABLES staging <-> prod (or RENAME under a lock) so
    promotion is atomic and the analytics agent never reads a half-swapped table.
    """
    prod_table = f"{ch.db('prod')}.{spec_id}_events"
    return prod_table
