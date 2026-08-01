"""OWNER B — JSONAllPathsWithTypes-style profiling of a spec's raw events.

Real version should push this into ClickHouse (`SELECT JSONAllPathsWithTypes(raw_json)
...` after landing, or a JSONExtract-based scan) rather than profiling in Python —
see base_context.md's own advice: "push aggregation into ClickHouse."
"""

from __future__ import annotations

from lal_imli.contracts import ColumnProfile, ProfileResult, SpecBundle
from lal_imli.tracing import traced

# Fixture below is real: computed by profiling
# Atlys/specs/01_express_checkout/events.ndjson (5507 rows) directly.
_EXPRESS_CHECKOUT_PROFILE = ProfileResult(
    spec_id="01_express_checkout",
    event_types=[
        "express_checkout_shown",
        "express_checkout_selected",
        "saved_method_used",
        "otp_entered",
        "express_payment_confirmed",
    ],
    columns=[
        ColumnProfile(path="event", inferred_type="LowCardinality(String)", cardinality=5, null_rate=0.0,
                       top_k=[("express_checkout_shown", 1650), ("express_checkout_selected", 1007), ("otp_entered", 1007)],
                       present_in_events=["all"]),
        ColumnProfile(path="timestamp", inferred_type="DateTime64(3)", cardinality=3049, null_rate=0.0,
                      present_in_events=["all"]),
        ColumnProfile(path="device_type", inferred_type="LowCardinality(String)", cardinality=4, null_rate=0.0,
                       top_k=[("ios", 2302), ("android", 1855), ("web-user-b2c", 1043)],
                       present_in_events=["all"]),
        ColumnProfile(path="os", inferred_type="LowCardinality(Nullable(String))", cardinality=5, null_rate=0.0692,
                       top_k=[("iOS", 2302), ("Android", 1474), ("Mac OS X", 753)],
                       present_in_events=["all"]),
        ColumnProfile(path="app_version", inferred_type="LowCardinality(String)", cardinality=3, null_rate=0.0,
                       top_k=[("7.45.2", 1929), ("7.44.0", 1856), ("7.46.0", 1722)],
                       present_in_events=["all"]),
        ColumnProfile(path="geoip_country_code", inferred_type="LowCardinality(String)", cardinality=7, null_rate=0.0,
                       top_k=[("IN", 3334), ("SG", 500), ("AE", 487)], present_in_events=["all"]),
        ColumnProfile(path="destination", inferred_type="LowCardinality(String)", cardinality=14, null_rate=0.0,
                       top_k=[("JP", 507), ("GB", 424), ("AU", 422)], present_in_events=["all"]),
        ColumnProfile(path="user_id", inferred_type="String", cardinality=1650, null_rate=0.0,
                      present_in_events=["all"]),
        ColumnProfile(path="application_id", inferred_type="String", cardinality=1650, null_rate=0.0,
                      present_in_events=["all"]),
        ColumnProfile(path="eligible", inferred_type="Nullable(UInt8)", cardinality=1, null_rate=0.7004,
                       present_in_events=["express_checkout_shown"]),
        ColumnProfile(path="shown_amount", inferred_type="Nullable(Float64)", cardinality=1479, null_rate=0.7004,
                       present_in_events=["express_checkout_shown"]),
        ColumnProfile(path="currency", inferred_type="LowCardinality(Nullable(String))", cardinality=7, null_rate=0.7004,
                       top_k=[("INR", 1007), ("AED", 153), ("SGD", 147)],
                       present_in_events=["express_checkout_shown"]),
        ColumnProfile(path="saved_method_type", inferred_type="LowCardinality(Nullable(String))", cardinality=3,
                       null_rate=0.8171, top_k=[("card", 342), ("upi", 337), ("wallet", 328)],
                       present_in_events=["express_checkout_selected"]),
        ColumnProfile(path="otp_attempts", inferred_type="Nullable(UInt8)", cardinality=3, null_rate=0.8171,
                       top_k=[("2", 355), ("3", 342), ("1", 310)], present_in_events=["otp_entered"]),
        ColumnProfile(path="otp_success", inferred_type="Nullable(UInt8)", cardinality=2, null_rate=0.8171,
                       top_k=[("true", 937), ("false", 70)], present_in_events=["otp_entered"]),
        ColumnProfile(path="payment.amount", inferred_type="Nullable(Float64)", cardinality=799, null_rate=0.8482,
                       present_in_events=["express_payment_confirmed"]),
        ColumnProfile(path="payment.currency", inferred_type="LowCardinality(Nullable(String))", cardinality=7,
                       null_rate=0.8482, present_in_events=["express_payment_confirmed"]),
        ColumnProfile(path="payment.latency_ms", inferred_type="Nullable(UInt32)", cardinality=743, null_rate=0.8482,
                       present_in_events=["express_payment_confirmed"]),
    ],
    anomalies=[
        "os is null on 381/5507 rows (6.9%) — all on client_lib='web-js'/'web-user-b2c'; envelope "
        "inconsistency for web, not a data quality bug.",
        "otp_attempts caps at 3 with no rows above — likely a client-side hard retry limit; confirm "
        "with spec before treating higher attempts as censored.",
        "otp_success is False on 70/1007 (7.0%) otp_entered rows — worth cutting by device_type/os "
        "before the analytics agent concludes anything (see K1 in base_context.md known-issues log).",
    ],
)


# STUB — OWNER B replaces this
@traced("instrumentation.profile", kind="tool")
def profile(spec: SpecBundle) -> ProfileResult:
    """Profile a spec's raw events. Real version scans spec.events_path (or the
    landed raw table) and computes types/cardinality/null-rate/top_k per JSON
    path, pushed into ClickHouse rather than iterated in Python.
    """
    if spec.spec_id == "01_express_checkout":
        return _EXPRESS_CHECKOUT_PROFILE
    # Any other spec: shape-compatible placeholder so the pipeline never crashes
    # on specs 02/04/05 (or the sealed hold-out) before Owner B wires the real thing.
    return ProfileResult(
        spec_id=spec.spec_id,
        event_types=["unknown_event"],
        columns=[ColumnProfile(path="event", inferred_type="String", cardinality=1, null_rate=0.0,
                                present_in_events=["all"])],
        anomalies=[f"STUB — OWNER B has not profiled {spec.spec_id!r} yet; this is a placeholder."],
    )
