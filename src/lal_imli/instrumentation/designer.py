"""OWNER B — LLM -> DDL under the rulebook. `design()` is the core of the
Instrumentation Agent: given a profile + the current context, produce a
SchemaProposal (CREATE TABLE, materialized views, the raw->prod mapping).

Real version prompts ANTHROPIC_MODEL_REASONING with the profile + rulebook.RULES
+ context, and parses the response into a SchemaProposal. The fixture below for
express_checkout is real, hand-designed DDL (not fabricated) that follows
rulebook.py's rules — good enough to create/load/query today.
"""

from __future__ import annotations

from lal_imli.contracts import ContextPack, ProfileResult, SchemaProposal, SpecBundle
from lal_imli.tracing import traced

_EXPRESS_CHECKOUT_DDL = """\
CREATE TABLE IF NOT EXISTS prod.express_checkout_events
(
    id String,
    timestamp DateTime64(3),
    event LowCardinality(String),
    user_id String,
    application_id String,
    device_type LowCardinality(String),
    os LowCardinality(Nullable(String)),
    app_version LowCardinality(String),
    geoip_country_code LowCardinality(String),
    destination LowCardinality(String),
    client_lib LowCardinality(String),
    eligible Nullable(UInt8),
    shown_amount Nullable(Float64),
    currency LowCardinality(Nullable(String)),
    saved_method_type LowCardinality(Nullable(String)),
    otp_attempts Nullable(UInt8),
    otp_success Nullable(UInt8),
    payment_amount Nullable(Float64),
    payment_currency LowCardinality(Nullable(String)),
    payment_latency_ms Nullable(UInt32)
)
ENGINE = MergeTree
PARTITION BY toYYYYMM(timestamp)
ORDER BY (event, destination, toDate(timestamp), application_id)
TTL toDate(timestamp) + INTERVAL 18 MONTH
"""

_EXPRESS_CHECKOUT_MV = """\
CREATE MATERIALIZED VIEW IF NOT EXISTS prod.express_checkout_funnel_daily
ENGINE = AggregatingMergeTree
ORDER BY (event, destination, device_type, day)
AS SELECT
    event,
    destination,
    device_type,
    toDate(timestamp) AS day,
    uniqState(application_id) AS applications_state
FROM prod.express_checkout_events
GROUP BY event, destination, device_type, day
"""

_EXPRESS_CHECKOUT_MAPPING = """\
INSERT INTO prod.express_checkout_events
SELECT
    id, timestamp, event, user_id, application_id,
    device_type, os, app_version, geoip_country_code, destination, client_lib,
    eligible, shown_amount, currency,
    saved_method_type,
    otp_attempts, otp_success,
    payment.amount AS payment_amount, payment.currency AS payment_currency,
    payment.latency_ms AS payment_latency_ms
FROM staging.express_checkout_events_v1
"""


# STUB — OWNER B replaces this
@traced("instrumentation.design", kind="llm")
def design(spec: SpecBundle, profile: ProfileResult, context: ContextPack, version: int = 1) -> SchemaProposal:
    """Design a SchemaProposal from a profile + context. Real version prompts
    ANTHROPIC_MODEL_REASONING; this fixture is real DDL for express_checkout,
    hand-designed to follow rulebook.RULES (R1-R6).
    """
    if spec.spec_id != "01_express_checkout":
        return SchemaProposal(
            version=version,
            ddl=f"-- STUB — OWNER B has not designed a schema for {spec.spec_id!r} yet.\n"
            f"CREATE TABLE IF NOT EXISTS prod.{spec.spec_id}_events (id String, timestamp DateTime64(3), "
            "event LowCardinality(String)) ENGINE = MergeTree ORDER BY (event, toDate(timestamp))",
            mv_ddl=[],
            mapping_sql=f"-- STUB — no mapping designed yet for {spec.spec_id!r}",
            rationale={"note": "placeholder proposal, not yet reviewed against a real profile"},
            order_by_reason="placeholder — replace once Owner B profiles this spec",
        )
    return SchemaProposal(
        version=version,
        ddl=_EXPRESS_CHECKOUT_DDL,
        mv_ddl=[_EXPRESS_CHECKOUT_MV],
        mapping_sql=_EXPRESS_CHECKOUT_MAPPING,
        rationale={
            "order_by": "R1/R2 — leads with `event` (every PM question filters by funnel step first), "
            "then `destination` (second most common cut), then a date grain for range scans; "
            "deliberately NOT id-first, unlike the legacy 8 tables (base_context.md notes that's a "
            "template legacy the funnel queries never actually use).",
            "partition": "R3 — toYYYYMM(timestamp), consistent with the existing 8 tables.",
            "types": "R4/R5 — device_type/os/app_version/geo/destination/currency are LowCardinality "
            "(cardinality <=14 per profiler.py); event-specific fields (shown_amount, otp_*, payment_*) "
            "are Nullable since they're only present on one of the 5 event types.",
            "mv": "R6 — express_checkout_funnel_daily answers the spec's own 'does Express lift "
            "conversion' and 'which segments adopt Express most' questions without a full scan.",
        },
        order_by_reason="(event, destination, toDate(timestamp), application_id) — every PM question in "
        "spec.md filters by funnel step and cuts by destination/device before anything else; "
        "application_id last supports the funnel-join pattern in base_context.md section 6.",
    )
