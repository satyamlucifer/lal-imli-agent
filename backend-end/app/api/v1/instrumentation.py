"""Instrumentation Agent — API router."""

from fastapi import APIRouter, HTTPException

from app.agents.context_agent import ContextAgent
from app.agents.instrumentation_agent import InstrumentationAgent
from app.schemas.models import FeatureSpec, InstrumentationResult

router = APIRouter(prefix="/instrumentation")

_agent = InstrumentationAgent()
_context = ContextAgent()


@router.post("/run", response_model=InstrumentationResult, summary="Run Instrumentation Agent")
async def run_instrumentation(spec: FeatureSpec) -> InstrumentationResult:
    """
    Accept a feature spec and return a generated ClickHouse schema.
    The agent will also execute the DDL and update the context layer.
    """
    context_text = _context.get_context_text()
    result = await _agent.run(spec, context_text)

    # Keep context layer fresh after a successful schema execution
    if result.schema and result.status.value == "success":
        await _context.update_from_new_table(
            table_name=result.schema.table_name,
            ddl=result.schema.ddl,
            rationale=result.schema.rationale,
        )

    return result


@router.get("/history", summary="List past instrumentation runs")
async def list_runs() -> list[dict]:
    """Placeholder — will be backed by a ClickHouse runs table."""
    return []
