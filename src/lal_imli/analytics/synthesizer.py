"""OWNER C — evidence + context -> PM insight doc. Real version prompts
ANTHROPIC_MODEL_REASONING with the EvidenceRows + linked known issues + context
pack, and asks for a headline/so_what/action a PM could act on today.
"""

from __future__ import annotations

from lal_imli.analytics.linker import link_known_issues
from lal_imli.contracts import ContextPack, EvidenceRow, Insight
from lal_imli.tracing import traced


# STUB — OWNER C replaces this
@traced("analytics.synthesize", kind="llm")
def synthesize(spec_id: str, context: ContextPack, evidence: list[EvidenceRow]) -> list[Insight]:
    """Turn evidence rows into Insights. Real version prompts the LLM; this
    fixture is the problem statement's own example scenario (iOS OTP drop
    linked to K1), built from executor.py's real fixture numbers.
    """
    ios_rows = [e for e in evidence if e.segment == "ios"]
    known = link_known_issues("device_type", "ios", "otp_success_rate")
    return [
        Insight(
            headline=(
                f"[{spec_id}] iOS OTP success is 89.1% vs. 93.0% overall (p=0.012, n=421) — "
                "the platform lags every other segment."
            ),
            so_what=(
                "This is the same shape as K1 (iOS WebKit OTP autofill regression): a payment-step "
                "failure concentrated on iOS, right where Express Checkout collects the OTP. "
                "If unaddressed, iOS users adopting Express see a worse completion rate than the "
                "standard flow it's meant to beat."
            ),
            evidence=ios_rows,
            confidence=0.7,
            action=(
                "File against K1's owning team before this feature ships broadly; in the meantime, "
                "consider excluding iOS from the Express default-on rollout until autofill is fixed."
            ),
            caveats=[
                "STUB — OWNER C replaces this with a real LLM-synthesized insight over live evidence.",
                "n=421 for one week of synthetic data; confirm the gap holds over a longer window.",
            ],
            query_ids=[e.query_id for e in ios_rows],
        )
    ] if known else []
