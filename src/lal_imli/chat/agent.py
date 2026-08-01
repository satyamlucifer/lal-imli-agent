"""Shared agent reply logic for Streamlit Chat + OpenAI-compat API."""

from __future__ import annotations

import re

from lal_imli.chat import llm_router
from lal_imli.chat.tools import (
    add_question,
    analyze_spec,
    ask_question,
    plan_queries,
    preprod_status,
    publish_spec,
    revise_schema,
)
from lal_imli.workflow import latest_stage

_SPEC_RE = re.compile(r"\b((?:0[1-5]_)?[a-z][a-z0-9_]{2,})\b", re.I)
_DEFAULT_SPEC = "01_express_checkout"
_ADD_Q = re.compile(
    r"(?:add\s+(?:a\s+)?(?:pm\s+)?question(?:\s+for\s+(\S+))?)\s*[:\-]\s*(.+)$",
    re.I | re.S,
)

KNOWN_SPECS = (
    "01_express_checkout",
    "02_group_family",
    "03_status_sharing",
    "04_abandoned_checkout_recovery",
    "05_instant_forex",
)


def detect_spec(text: str, fallback: str | None = None) -> str:
    lower = text.lower()
    for known in KNOWN_SPECS:
        if known in lower:
            return known
    m = _SPEC_RE.search(text.replace("-", "_"))
    if m:
        return m.group(1).lower()
    return (fallback or _DEFAULT_SPEC).strip() or _DEFAULT_SPEC


def agent_reply(user_text: str, *, default_spec: str | None = None) -> str:
    """Route a user message to preprod tools or analytics (same brain as LibreChat)."""
    text = user_text.strip()
    lower = text.lower()
    spec_id = detect_spec(text, fallback=default_spec)

    add_m = _ADD_Q.search(text)
    if add_m:
        sid = (add_m.group(1) or spec_id).strip().rstrip(":")
        question = add_m.group(2).strip()
        try:
            return add_question(sid, question)
        except Exception as exc:  # noqa: BLE001
            return f"Could not queue question: {exc}"

    if "publish" in lower and "add question" not in lower:
        try:
            return publish_spec(spec_id)
        except Exception as exc:  # noqa: BLE001
            return f"Publish failed: {exc}"

    if re.search(r"\brevise\b", lower):
        try:
            return revise_schema(spec_id)
        except Exception as exc:  # noqa: BLE001
            return f"Revise failed: {exc}"

    if any(k in lower for k in ("preprod", "staging status", "gate status", "queued question")):
        return preprod_status(spec_id)

    stage = latest_stage(spec_id)
    if stage and stage.stage in {"instrumented", "revising"}:
        if any(k in lower for k in ("analyze", "insight", "otp", "conversion", "plan")):
            tip = (
                f"Spec `{spec_id}` is still in **{stage.stage}** (staging `{stage.staging_table}`). "
                f"Publish first for prod analytics, or say `publish {spec_id}`.\n\n"
                + preprod_status(spec_id)
            )
            if "plan" in lower:
                return tip + "\n\n" + plan_queries(spec_id)
            return tip

    if any(k in lower for k in ("plan only", "query plan", "plan_queries", "show plan")):
        tool_md = plan_queries(spec_id)
    elif any(k in lower for k in ("analyze", "full insights", "run analytics", "analyze_spec")) and "?" not in text:
        tool_md = analyze_spec(spec_id)
    else:
        tool_md = ask_question(spec_id, text)

    cfg = llm_router.load_llm_config()
    if not llm_router.has_any_provider(cfg):
        return tool_md
    try:
        return llm_router.complete(
            [
                {
                    "role": "system",
                    "content": (
                        "You are the lal_imli analytics / instrumentation assistant. "
                        "Summarize tool results for a PM. Keep numbers. Be concise."
                    ),
                },
                {"role": "user", "content": f"User asked:\n{text}\n\nTool result:\n{tool_md}"},
            ],
            cfg=cfg,
        )
    except llm_router.AllProvidersFailed:
        return tool_md
