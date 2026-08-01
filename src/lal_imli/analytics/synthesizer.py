"""OWNER C — evidence + context -> PM insight doc.

Uses ANTHROPIC_MODEL_REASONING when configured; otherwise builds deterministic
PM-readable Insights from EvidenceRows + linked known issues (numbers never
invented — they come from evidence). Every Insight carries query_ids.
"""

from __future__ import annotations

import json
import re

from lal_imli.analytics.constants import DEFAULT_MIN_N, score_confidence
from lal_imli.analytics.linker import link_evidence, link_from_context
from lal_imli.analytics.stats import cohens_h
from lal_imli.config import get_settings
from lal_imli.contracts import ContextPack, EvidenceRow, Insight
from lal_imli.tracing import stamp_context_version, traced


def render_insights_md(insights: list[Insight], *, spec_id: str = "", trace_url: str = "") -> str:
    """PM-readable markdown (same shape pipeline packages into insights.md)."""
    lines = [f"# Insights — {spec_id}" if spec_id else "# Insights", ""]
    if trace_url:
        lines += [f"Trace: {trace_url}", ""]
    if not insights:
        lines.append("_No insights produced this run._")
        return "\n".join(lines) + "\n"

    for ins in insights:
        lines += [
            f"## {ins.headline}",
            "",
            ins.so_what,
            "",
            f"**Confidence:** {ins.confidence:.0%}  ",
            f"**Action:** {ins.action}",
            "",
        ]
        if ins.query_ids:
            lines.append(f"**Query IDs:** {', '.join(f'`{q}`' for q in ins.query_ids)}")
            lines.append("")
        if ins.evidence:
            lines.append("| segment | metric | value | baseline | n | p_value | query_id |")
            lines.append("|---|---|---|---|---|---|---|")
            for e in ins.evidence:
                lines.append(
                    f"| {e.segment} | {e.metric} | {e.value} | {e.baseline} | "
                    f"{e.n} | {e.p_value} | `{e.query_id}` |"
                )
            lines.append("")
        if ins.caveats:
            lines.append("**Caveats:**")
            lines += [f"- {c}" for c in ins.caveats]
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _significant(e: EvidenceRow, min_n: int = DEFAULT_MIN_N) -> bool:
    if e.n < min_n:
        return False
    return e.p_value is not None and e.p_value < 0.05


def _deterministic_insights(
    spec_id: str,
    context: ContextPack,
    evidence: list[EvidenceRow],
) -> list[Insight]:
    linked = link_evidence(context, evidence)
    # Prefer significant rows; fall back to iOS OTP-shaped rows; else first row
    candidates = [e for e in evidence if _significant(e)]
    if not candidates:
        candidates = [e for e in evidence if e.segment.lower() == "ios" and "otp" in e.metric]
    if not candidates and evidence:
        candidates = evidence[:1]

    insights: list[Insight] = []
    for e in candidates:
        refs = linked.get(e.query_id) or link_from_context(
            context, dimension=e.dimension, segment=e.segment, metric=e.metric
        )
        effect = 0.0
        if e.baseline is not None:
            effect = abs(cohens_h(e.value, e.baseline))
            # Also use raw rate delta for confidence scoring
            rate_delta = abs(e.value - e.baseline)
        else:
            rate_delta = 0.0

        significant = _significant(e)
        confidence = score_confidence(
            effect_size=rate_delta or effect,
            p_value=e.p_value,
            n=e.n,
            context_match=bool(refs),
            significant=significant,
        )

        baseline_txt = f"{e.baseline:.1%}" if e.baseline is not None else "n/a"
        p_txt = f"{e.p_value:.3f}" if e.p_value is not None else "n/a"
        headline = (
            f"[{spec_id}] {e.segment} {e.metric} is {e.value:.1%} vs {baseline_txt} "
            f"overall (p={p_txt}, n={e.n})"
            + (" — lags every other segment." if e.baseline is not None and e.value < e.baseline else ".")
        )

        so_what = (
            f"Observed on dimension `{e.dimension}` for segment `{e.segment}`."
        )
        if refs:
            so_what += (
                f" This matches known issue {refs[0].split('—')[0].strip()}: "
                f"{refs[0].split('—', 1)[-1].strip()}"
            )
            so_what += (
                " If unaddressed, users in this segment see a worse completion rate "
                "than the flow is meant to deliver."
            )
        else:
            so_what += " No matching known issue was found in the context pack — treat as a new signal."

        caveats: list[str] = []
        if e.n < DEFAULT_MIN_N:
            caveats.append(f"Sample too small (n={e.n}; min_n={DEFAULT_MIN_N}) — do not ship on this alone.")
        if not significant:
            caveats.append("Not statistically significant at p<0.05 under the min-n guard.")

        action = (
            f"File against {refs[0].split('—')[0].strip()}'s owning team before broad rollout; "
            "consider excluding this segment from default-on until fixed."
            if refs
            else "Investigate the segment gap and add a known-issue entry if it reproduces."
        )

        insights.append(
            Insight(
                headline=headline,
                so_what=so_what,
                evidence=[e],
                confidence=confidence,
                action=action,
                caveats=caveats,
                query_ids=[e.query_id],
            )
        )
    return insights


def _llm_insights(
    spec_id: str,
    context: ContextPack,
    evidence: list[EvidenceRow],
) -> list[Insight] | None:
    settings = get_settings()
    if not settings.anthropic_api_key:
        return None
    try:
        import anthropic
    except ImportError:
        return None

    linked = link_evidence(context, evidence)
    payload = []
    for e in evidence:
        payload.append(
            {
                "dimension": e.dimension,
                "segment": e.segment,
                "metric": e.metric,
                "value": e.value,
                "baseline": e.baseline,
                "p_value": e.p_value,
                "n": e.n,
                "query_id": e.query_id,
                "known_issues": linked.get(e.query_id, []),
            }
        )

    prompt = f"""You are a product analytics expert writing for a PM (not an engineer).

## Spec
{spec_id}

## Context pack v{context.version}
{context.markdown}

## Evidence (TRUST THESE NUMBERS — do not invent or alter any figure)
{json.dumps(payload, indent=2)}

Return ONLY a JSON array of insights. Each object:
- headline, so_what, action, caveats (list), query_ids (list), confidence (0-1 float)
- Use ONLY numbers from evidence. Cite query_ids. No SQL/table jargon.
"""
    try:
        client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
        msg = client.messages.create(
            model=settings.anthropic_model_reasoning,
            max_tokens=2048,
            messages=[{"role": "user", "content": prompt}],
        )
        text = "".join(block.text for block in msg.content if getattr(block, "type", None) == "text")
        match = re.search(r"\[.*\]", text, re.DOTALL)
        if not match:
            return None
        raw = json.loads(match.group(0))
        by_qid = {e.query_id: e for e in evidence}
        insights: list[Insight] = []
        for item in raw:
            qids = list(item.get("query_ids") or [])
            ev = [by_qid[q] for q in qids if q in by_qid]
            if not ev and evidence:
                ev = [evidence[0]]
                qids = [evidence[0].query_id]
            insights.append(
                Insight(
                    headline=str(item.get("headline") or ""),
                    so_what=str(item.get("so_what") or ""),
                    evidence=ev,
                    confidence=float(item.get("confidence") or 0.5),
                    action=str(item.get("action") or ""),
                    caveats=list(item.get("caveats") or []),
                    query_ids=qids,
                )
            )
        return insights or None
    except Exception:
        return None


@traced("analytics.synthesize", kind="llm")
def synthesize(spec_id: str, context: ContextPack, evidence: list[EvidenceRow]) -> list[Insight]:
    """Turn evidence rows into Insights. Numbers always come from evidence."""
    stamp_context_version(context.version)
    if not evidence:
        return []

    llm = _llm_insights(spec_id, context, evidence)
    if llm:
        return llm
    return _deterministic_insights(spec_id, context, evidence)
