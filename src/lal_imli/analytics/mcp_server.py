"""OWNER C — expose the Analytics Agent over MCP so it can be driven from
LibreChat (or any MCP client). `make mcp` runs this as a stdio server.

Real version should add tools for planner.plan / executor.execute_plan /
synthesizer.synthesize individually so a chat client can drive each step; the
single `analyze_spec` tool below is a stub that wires them together end to end.
"""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from lal_imli.analytics.executor import execute_plan
from lal_imli.analytics.planner import plan
from lal_imli.analytics.synthesizer import synthesize
from lal_imli.platform_.context_store import read_context

mcp = FastMCP("lal-imli-analytics")


# STUB — OWNER C replaces this
@mcp.tool()
def analyze_spec(spec_id: str) -> str:
    """Run the Analytics Agent for one already-instrumented spec and return its
    insights as markdown. Real version should also accept a free-text PM
    question and answer it against the live context pack.
    """
    context = read_context()
    items = plan(spec_id, context)
    evidence = execute_plan(items)
    insights = synthesize(spec_id, context, evidence)
    if not insights:
        return f"No insights for {spec_id} yet (STUB analytics agent)."
    lines = [f"# Insights — {spec_id}", ""]
    for ins in insights:
        lines += [f"## {ins.headline}", "", ins.so_what, "", f"**Action:** {ins.action}", ""]
    return "\n".join(lines)


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
