"""OWNER C — expose the Analytics Agent over MCP (`make mcp`).

Tools share the identical plan → execute → synthesize path as pipeline.py
step 9 and the chat follow-up tool — no parallel code path.
"""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from lal_imli.analytics.executor import execute_plan
from lal_imli.analytics.planner import plan
from lal_imli.analytics.synthesizer import render_insights_md, synthesize
from lal_imli.platform_.context_store import read_context

mcp = FastMCP("lal-imli-analytics")


def _analyze(spec_id: str) -> str:
    context = read_context()
    items = plan(spec_id, context)
    evidence = execute_plan(items)
    insights = synthesize(spec_id, context, evidence)
    return render_insights_md(insights, spec_id=spec_id)


@mcp.tool()
def analyze_spec(spec_id: str) -> str:
    """Run the Analytics Agent for one already-instrumented spec → insights markdown."""
    return _analyze(spec_id)


@mcp.tool()
def ask_question(spec_id: str, question: str) -> str:
    """Chat follow-up: same capped executor + context pack path as analyze_spec.

    The question is recorded in the returned markdown; planning still uses the
    context pack + promoted feature table for `spec_id` (planner is spec-scoped
    until free-text question routing lands).
    """
    md = _analyze(spec_id)
    return f"**Question:** {question}\n\n{md}"


@mcp.tool()
def plan_queries(spec_id: str) -> str:
    """Return the query plan (names + cross_table flags) without executing."""
    context = read_context()
    items = plan(spec_id, context)
    lines = [f"# Plan — {spec_id}", ""]
    for i in items:
        flag = "cross_table" if i.cross_table else "feature_only"
        lines.append(f"- **{i.name}** [{flag}] dim={i.dimension}")
        if i.purpose:
            lines.append(f"  - {i.purpose}")
    return "\n".join(lines)


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
