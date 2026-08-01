"""Traces — API router.

Proxies Langfuse trace data back to the frontend so it doesn't need
a separate Langfuse SDK integration.
"""

from fastapi import APIRouter, HTTPException
import httpx

from app.core.config import settings

router = APIRouter(prefix="/traces")


@router.get("/{trace_id}", summary="Fetch a single Langfuse trace")
async def get_trace(trace_id: str) -> dict:
    """Proxy a single trace from Langfuse."""
    if not settings.LANGFUSE_SECRET_KEY:
        raise HTTPException(status_code=503, detail="Langfuse not configured")

    url = f"{settings.LANGFUSE_HOST}/api/public/traces/{trace_id}"
    auth = (settings.LANGFUSE_PUBLIC_KEY, settings.LANGFUSE_SECRET_KEY)

    async with httpx.AsyncClient() as client:
        resp = await client.get(url, auth=auth, timeout=10)

    if resp.status_code == 404:
        raise HTTPException(status_code=404, detail="Trace not found")

    return resp.json()


@router.get("/", summary="List recent traces")
async def list_traces(limit: int = 20) -> dict:
    """List the most recent traces from Langfuse."""
    if not settings.LANGFUSE_SECRET_KEY:
        return {"data": [], "meta": {"total": 0}}

    url = f"{settings.LANGFUSE_HOST}/api/public/traces"
    auth = (settings.LANGFUSE_PUBLIC_KEY, settings.LANGFUSE_SECRET_KEY)

    async with httpx.AsyncClient() as client:
        resp = await client.get(url, auth=auth, params={"limit": limit}, timeout=10)

    return resp.json()
