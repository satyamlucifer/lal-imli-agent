"""OWNER C — shared analytics constants and confidence scoring.

Kept inside analytics/ (not contracts.py) so we never touch frozen files.
"""

from __future__ import annotations

import math
import re

# Existing 8 baseline tables (architecture §6) — cross-table plans must touch ≥1
BASELINE_TABLES: tuple[str, ...] = (
    "destination_card_clicked",
    "application_started",
    "pay_now_clicked",
    "purchase_completed",
    "documents_uploaded",
    "form_completed",
    "payment_attempted",
    "visa_decision",
)

DEFAULT_MIN_N = 30

# Known-issue id aliases parsed from context pack markdown
KNOWN_ISSUE_ALIASES: dict[str, str] = {
    "ios webkit otp": "K1",
    "ios_webkit_otp": "K1",
    "otp autofill": "K1",
}


def score_confidence(
    *,
    effect_size: float,
    p_value: float | None,
    n: int,
    context_match: bool,
    significant: bool,
    min_n: int = DEFAULT_MIN_N,
) -> float:
    """Deterministic confidence = f(effect_size, p_value, n, context_match).

    Showcase target: |effect|~0.16, p≪0.05, n≈400+, match → ~0.7–0.91.
    Small-n stays low even with a large gap.
    """
    if n < min_n:
        base = 0.15 + min(0.15, abs(effect_size) * 0.3)
        return round(min(0.35, base), 3)

    conf = 0.35
    conf += min(0.25, math.log10(max(n, 1)) / 12.0)
    conf += min(0.20, abs(effect_size) * 1.1)

    if significant and p_value is not None:
        if p_value < 0.001:
            conf += 0.18
        elif p_value < 0.01:
            conf += 0.12
        elif p_value < 0.05:
            conf += 0.06
    elif not significant:
        conf -= 0.15

    if context_match:
        conf += 0.15

    return round(max(0.0, min(1.0, conf)), 3)


def parse_known_issues(markdown: str) -> list[dict[str, str]]:
    """Extract known-issue bullets from a ContextPack markdown blob.

    Recognizes lines like:
      - K1: iOS WebKit OTP autofill regression — ...
      - K1 — iOS WebKit OTP ...
    """
    issues: list[dict[str, str]] = []
    for line in markdown.splitlines():
        m = re.match(
            r"^\s*[-*]\s*(K\d+)\s*[:—–-]\s*(.+)$",
            line.strip(),
            flags=re.IGNORECASE,
        )
        if not m:
            continue
        issue_id = m.group(1).upper()
        description = m.group(2).strip()
        issues.append({"issue_id": issue_id, "description": description, "raw": line.strip()})
    return issues


def feature_table_name(spec_id: str, prod_db: str = "prod") -> str:
    """Canonical promoted feature table name used by platform_/instrumentation stubs."""
    return f"{prod_db}.{spec_id}_events"
