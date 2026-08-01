"""Analytics Agent — API router."""

from fastapi import APIRouter

from app.agents.analytics_agent import AnalyticsAgent
from app.agents.context_agent import ContextAgent
from app.schemas.models import AnalyticsQuery, AnalyticsResult

router = APIRouter(prefix="/analytics")

_agent = AnalyticsAgent()
_context = ContextAgent()


@router.post("/ask", response_model=AnalyticsResult, summary="Ask the Analytics Agent a question")
async def ask(query: AnalyticsQuery) -> AnalyticsResult:
    """
    Submit a natural-language question. The agent generates SQL, queries
    ClickHouse, and returns structured insights with confidence scores.
    """
    context_text = _context.get_context_text()
    return await _agent.run(query, context_text)
