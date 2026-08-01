"""OWNER C — known-issue retrieval: match a candidate insight against
base_context.md's known-issues log (K1-K7) so the synthesizer can say *why*,
not just *what* (the problem statement's own express_checkout example: linking
an iOS drop to the K1 OTP autofill regression).
"""

from __future__ import annotations

from lal_imli.tracing import traced


# STUB — OWNER C replaces this
@traced("analytics.link_known_issues", kind="tool")
def link_known_issues(dimension: str, segment: str, metric: str) -> list[str]:
    """Real version embeds/keyword-matches against the context pack's known-issues
    section. This fixture hard-codes the one match the express_checkout OTP
    fixture in executor.py is designed to trigger.
    """
    if dimension == "device_type" and segment == "ios" and "otp" in metric:
        return ["K1 — iOS WebKit OTP autofill regression (base_context.md section 5)"]
    return []
