"""OWNER A — dedup / malformed / quarantine rules applied during promotion.

Real implementation should express each rule as a predicate + a reason string,
run them in ClickHouse (not in Python row-by-row), and write rejected rows to
a `<table>_quarantine` table rather than dropping them silently.
"""

from __future__ import annotations

from lal_imli.contracts import QualityReport
from lal_imli.tracing import traced


# STUB — OWNER A replaces this
@traced("platform.check_quality", kind="tool")
def check_quality(spec_id: str, table: str) -> QualityReport:
    """Run dedup/malformed/quarantine rules against a staging table.

    Real version: `SELECT count() FROM {table} WHERE <rule>` per rule, in one
    pass if possible; rejects go to `{table}_quarantine` with the failing rule
    name attached so a human can inspect them later.
    """
    # Fixture numbers below are the real row counts for 01_express_checkout
    # (5507 raw rows across 5 event types), with plausible synthetic quarantine.
    return QualityReport(
        total_rows=5507,
        accepted=5462,
        quarantined=45,
        by_rule={
            "duplicate_id": 21,
            "malformed_envelope": 14,
            "negative_or_null_amount": 10,
        },
        notes=[
            f"STUB — OWNER A replaces this. spec_id={spec_id!r}, table={table!r}.",
            "duplicate_id: same event 'id' landed twice (retry at the client SDK level).",
            "malformed_envelope: missing device_type/os on a non-web client_lib row.",
            "negative_or_null_amount: shown_amount/payment.amount <= 0, likely a currency-conversion glitch.",
        ],
    )
