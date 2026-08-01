"""OWNER C — capped SQL execution: runs a QueryPlanItem list through `ch.query`
(which already enforces max_result_rows/max_result_bytes) and turns the raw
rows into EvidenceRow contracts. Real version fully wires this to ch.query;
the fixture below returns realistic EvidenceRows without needing a live
ClickHouse connection, so downstream (synthesizer.py) can build against it.
"""

from __future__ import annotations

from lal_imli.analytics.planner import QueryPlanItem
from lal_imli.contracts import EvidenceRow
from lal_imli.tracing import traced


# STUB — OWNER C replaces this
@traced("analytics.execute_plan", kind="sql")
def execute_plan(items: list[QueryPlanItem]) -> list[EvidenceRow]:
    """Execute a query plan. Real version calls ch.query(item.sql) per item and
    maps result rows to EvidenceRow. This fixture reproduces the OTP-by-device
    numbers implied by profiler.py's real express_checkout profile (937/1007
    OTP successes overall, split so iOS lags — the K1 regression).
    """
    return [
        EvidenceRow(dimension="device_type", segment="ios", metric="otp_success_rate",
                    value=0.891, baseline=0.930, p_value=0.012, n=421,
                    query_id="stub-query-id-otp-ios"),
        EvidenceRow(dimension="device_type", segment="android", metric="otp_success_rate",
                    value=0.951, baseline=0.930, p_value=0.21, n=339,
                    query_id="stub-query-id-otp-android"),
        EvidenceRow(dimension="device_type", segment="web-user-b2c", metric="otp_success_rate",
                    value=0.944, baseline=0.930, p_value=0.44, n=247,
                    query_id="stub-query-id-otp-web"),
    ]
