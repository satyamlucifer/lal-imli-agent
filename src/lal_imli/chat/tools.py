"""Shared tool surface for MCP + LibreChat (analytics + preprod workflow)."""

from __future__ import annotations

from lal_imli.analytics.executor import execute_plan
from lal_imli.analytics.planner import plan
from lal_imli.analytics.synthesizer import render_insights_md, synthesize
from lal_imli.platform_.context_store import read_context
from lal_imli.workflow import (
    add_preprod_question,
    latest_stage,
    list_preprod_runs,
    publish,
    revise,
)


def analyze_spec(spec_id: str) -> str:
    """Run the Analytics Agent for one already-instrumented / published spec."""
    context = read_context()
    items = plan(spec_id, context)
    evidence = execute_plan(items)
    insights = synthesize(spec_id, context, evidence)
    return render_insights_md(insights, spec_id=spec_id)


def ask_question(spec_id: str, question: str) -> str:
    """Chat follow-up on published analytics (prod tables)."""
    md = analyze_spec(spec_id)
    return f"**Question:** {question}\n\n{md}"


def plan_queries(spec_id: str) -> str:
    """Return the query plan without executing."""
    context = read_context()
    items = plan(spec_id, context)
    lines = [f"# Plan — {spec_id}", ""]
    for i in items:
        flag = "cross_table" if i.cross_table else "feature_only"
        lines.append(f"- **{i.name}** [{flag}] dim={i.dimension}")
        if i.purpose:
            lines.append(f"  - {i.purpose}")
    return "\n".join(lines)


def preprod_status(spec_id: str) -> str:
    state = latest_stage(spec_id)
    if state is None:
        open_runs = list_preprod_runs(spec_id)
        if not open_runs:
            return f"No preprod run for `{spec_id}`. Upload + instrument in Streamlit first."
        state = open_runs[0]
    lines = [
        f"# Preprod — {spec_id}",
        f"- run_id: `{state.run_id}`",
        f"- stage: **{state.stage}**",
        f"- staging_table: `{state.staging_table}`",
        f"- schema_version: {state.schema_version}",
        "",
        "## Queued PM questions",
    ]
    if state.extra_questions:
        lines += [f"- {q}" for q in state.extra_questions]
    else:
        lines.append("_none_")
    if state.stage != "published":
        lines += [
            "",
            "Say `add question for {spec}: …`, `revise {spec}`, or `publish {spec}`.".format(spec=spec_id),
        ]
    return "\n".join(lines)


def add_question(spec_id: str, question: str) -> str:
    state = add_preprod_question(spec_id, question)
    return (
        f"Queued PM question on `{state.run_id}` (still staging / preprod).\n"
        f"- {question.strip()}\n\n"
        f"Say `revise {spec_id}` to re-design the schema with this question, "
        f"or `publish {spec_id}` when ready."
    )


def revise_schema(spec_id: str) -> str:
    state = revise(spec_id)
    return (
        f"Revised schema for `{spec_id}`.\n"
        f"- new run: `{state.run_id}`\n"
        f"- staging: `{state.staging_table}`\n"
        f"- version: {state.schema_version}\n"
        f"- questions applied: {len(state.extra_questions)}\n"
    )


def publish_spec(spec_id: str) -> str:
    artifacts = publish(spec_id)
    md = render_insights_md(artifacts.insights, spec_id=spec_id)
    return (
        f"**Published** `{spec_id}` to prod (`prod.{spec_id}_events`).\n"
        f"Insights: {len(artifacts.insights)}\n\n{md}"
    )
