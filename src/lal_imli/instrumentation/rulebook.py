"""Instrumentation schema rules as executable metadata."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Rule:
    id: str
    description: str
    applies_to: str


RULES: list[Rule] = [
    Rule("R1", "Create one feature fact table, not one table per event.", "table_shape"),
    Rule("R2", "Include `event_type LowCardinality(String)` in every feature fact table.", "table_shape"),
    Rule("R3", "Never use Nullable columns; use deterministic defaults instead.", "types"),
    Rule("R4", "Any 32-char lowercase hex id must be FixedString(32), never UUID.", "types"),
    Rule("R5", "ORDER BY must be cardinality-ascending and must never start with any id column.", "order_by"),
    Rule("R6", "PARTITION BY must be toYYYYMM(timestamp).", "partition"),
    Rule("R7", "Raw tables keep 180d retention and recompress after 30d.", "ttl"),
    Rule("R8", "Materialized views earn their keep only when tied to a PM question or benchmark.", "mv"),
]

COMMON_ENVELOPE_PATHS: tuple[str, ...] = (
    "id",
    "timestamp",
    "event",
    "user_id",
    "application_id",
    "device_type",
    "os",
    "app_version",
    "geoip_country_code",
    "city",
    "client_lib",
    "destination",
)

ORDER_DIMENSION_CANDIDATES: tuple[str, ...] = (
    "device_type",
    "os",
    "geoip_country_code",
    "destination",
    "channel",
    "drop_step",
    "saved_method_type",
    "group_size",
    "to_currency",
    "status_shared",
)

ID_PATHS: tuple[str, ...] = ("id", "application_id", "group_id", "share_id")
