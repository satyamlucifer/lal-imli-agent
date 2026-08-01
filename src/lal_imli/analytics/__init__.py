"""Analytics Agent [C] — plan → execute → stats/link → synthesize + MCP."""

from lal_imli.analytics.executor import execute_plan
from lal_imli.analytics.linker import link_known_issues
from lal_imli.analytics.planner import QueryPlanItem, plan
from lal_imli.analytics.synthesizer import render_insights_md, synthesize

__all__ = [
    "QueryPlanItem",
    "execute_plan",
    "link_known_issues",
    "plan",
    "render_insights_md",
    "synthesize",
]
