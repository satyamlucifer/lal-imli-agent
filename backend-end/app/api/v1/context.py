"""Context Agent — API router."""

from fastapi import APIRouter, HTTPException

from app.agents.context_agent import ContextAgent
from app.schemas.models import ContextDiff, ContextEntry

router = APIRouter(prefix="/context")

_agent = ContextAgent()


@router.get("/", response_model=list[ContextEntry], summary="Get full context layer")
async def get_context() -> list[ContextEntry]:
    return _agent.get_all_entries()


@router.post("/upsert", response_model=ContextDiff, summary="Upsert context entries")
async def upsert(entries: list[ContextEntry]) -> ContextDiff:
    """Manually add or update context entries (e.g., known issues, metric definitions)."""
    return await _agent.bulk_upsert(entries)


@router.delete("/{key}", summary="Remove a context entry")
async def delete_entry(key: str) -> dict:
    store = _agent._store
    if not store.delete(key):
        raise HTTPException(status_code=404, detail=f"Key '{key}' not found")
    return {"deleted": key}
