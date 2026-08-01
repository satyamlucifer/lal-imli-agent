"""OWNER B — schema rules as data, not prose. The designer (designer.py) should
iterate RULES and apply each, so the "why" behind a DDL choice is traceable to
a rule id, not buried in an LLM's free-text rationale.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Rule:
    id: str
    description: str
    applies_to: str  # "order_by" | "partition" | "types" | "ttl" | "mv"


# STUB — OWNER B replaces/extends this
RULES: list[Rule] = [
    Rule("R1", "ORDER BY starts with the column most queries filter/group by, not an opaque id.", "order_by"),
    Rule("R2", "Never lead ORDER BY with a UUID or event id — see base_context.md's own flagged anti-pattern.", "order_by"),
    Rule("R3", "PARTITION BY toYYYYMM(timestamp) unless the spec's retention window says otherwise.", "partition"),
    Rule("R4", "Low-cardinality string columns (<=10k distinct) get LowCardinality(...).", "types"),
    Rule("R5", "Optional event-specific columns are Nullable; envelope columns present on every row are not.", "types"),
    Rule("R6", "A materialized view earns its keep only if it answers a PM question in the spec directly.", "mv"),
]
