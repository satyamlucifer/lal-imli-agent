"""MCP tools — analytics + preprod workflow (same as LibreChat chat tools)."""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from lal_imli.chat.tools import add_question as _add_question
from lal_imli.chat.tools import analyze_spec as _analyze_spec
from lal_imli.chat.tools import ask_question as _ask_question
from lal_imli.chat.tools import plan_queries as _plan_queries
from lal_imli.chat.tools import preprod_status as _preprod_status
from lal_imli.chat.tools import publish_spec as _publish_spec
from lal_imli.chat.tools import revise_schema as _revise_schema

mcp = FastMCP("lal-imli-analytics")


@mcp.tool()
def analyze_spec(spec_id: str) -> str:
    """Run analytics insights for a published / promoted spec."""
    return _analyze_spec(spec_id)


@mcp.tool()
def ask_question(spec_id: str, question: str) -> str:
    """Ask a follow-up analytics question (prod tables)."""
    return _ask_question(spec_id, question)


@mcp.tool()
def plan_queries(spec_id: str) -> str:
    """Return the analytics query plan without executing."""
    return _plan_queries(spec_id)


@mcp.tool()
def preprod_status(spec_id: str) -> str:
    """Show staging / preprod gate status and queued PM questions."""
    return _preprod_status(spec_id)


@mcp.tool()
def add_pm_question(spec_id: str, question: str) -> str:
    """Queue a PM question while schema is still in staging (preprod)."""
    return _add_question(spec_id, question)


@mcp.tool()
def revise_schema(spec_id: str) -> str:
    """Re-run design/validate with queued PM questions (still staging)."""
    return _revise_schema(spec_id)


@mcp.tool()
def publish_spec(spec_id: str) -> str:
    """Promote staging → prod and generate first analytics insights."""
    return _publish_spec(spec_id)


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
