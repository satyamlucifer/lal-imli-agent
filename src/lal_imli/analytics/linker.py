"""OWNER C — known-issue retrieval from the context pack (K1–K7).

Matches candidate evidence (dimension/segment/metric) against known-issue
bullets in ContextPack.markdown so the synthesizer can say *why*, not just
*what*. The express_checkout showcase: iOS OTP lag → K1.
"""

from __future__ import annotations

import re

from lal_imli.analytics.constants import parse_known_issues
from lal_imli.contracts import ContextPack, EvidenceRow
from lal_imli.tracing import traced


def _keywords(dimension: str, segment: str, metric: str) -> list[str]:
    blob = f"{dimension} {segment} {metric}".lower()
    tokens = re.findall(r"[a-z0-9]+", blob)
    extras: list[str] = []
    if "ios" in blob:
        extras += ["ios", "webkit"]
    if "otp" in blob:
        extras += ["otp", "autofill"]
    return list(dict.fromkeys(tokens + extras))


def link_from_context(
    context: ContextPack,
    *,
    dimension: str,
    segment: str,
    metric: str,
) -> list[str]:
    """Return human-readable known-issue refs matched from the context pack."""
    issues = parse_known_issues(context.markdown)
    kws = _keywords(dimension, segment, metric)
    if not kws:
        return []

    seg = segment.lower().strip()
    # Generic dimension/metric tokens alone must not match every OTP issue —
    # require the concrete segment (e.g. ios) to appear in the known-issue text.
    matched: list[str] = []
    for issue in issues:
        hay = f"{issue['issue_id']} {issue['description']}".lower()
        if seg and seg not in hay:
            continue
        if any(k in hay for k in kws):
            matched.append(f"{issue['issue_id']} — {issue['description']}")
    return matched


@traced("analytics.link_known_issues", kind="tool")
def link_known_issues(dimension: str, segment: str, metric: str) -> list[str]:
    """Match against the latest context pack's known-issues section.

    Signature kept stable for smoke tests / MCP. Loads context via read_context
    (Owner A's public API) rather than hard-coding K1 — still returns K1 for the
    iOS OTP fixture because the fixture markdown includes that bullet.
    """
    from lal_imli.platform_.context_store import read_context

    return link_from_context(
        read_context(),
        dimension=dimension,
        segment=segment,
        metric=metric,
    )


def link_evidence(context: ContextPack, evidence: list[EvidenceRow]) -> dict[str, list[str]]:
    """Map evidence query_id → matched known-issue refs."""
    out: dict[str, list[str]] = {}
    for e in evidence:
        refs = link_from_context(
            context,
            dimension=e.dimension,
            segment=e.segment,
            metric=e.metric,
        )
        if refs:
            out[e.query_id] = refs
    return out
