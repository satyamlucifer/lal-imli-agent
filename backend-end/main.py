"""
lal-imli-agent — FastAPI application entry point.

Starts the HTTP server and mounts all routers.
"""

from contextlib import asynccontextmanager
from typing import AsyncGenerator

import structlog
import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import instrumentation, analytics, context, traces
from app.core.config import settings
from app.core.logging import configure_logging
from app.db.clickhouse import get_clickhouse_client

log = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Startup / shutdown lifecycle."""
    configure_logging()
    log.info("Starting lal-imli-agent", env=settings.APP_ENV)

    # Verify ClickHouse connectivity
    client = get_clickhouse_client()
    client.command("SELECT 1")
    log.info("ClickHouse connection verified", host=settings.CLICKHOUSE_HOST)

    yield

    log.info("Shutting down lal-imli-agent")


def create_app() -> FastAPI:
    app = FastAPI(
        title="Lal Imli — Agentic Analytics API",
        description=(
            "Instrumentation, Analytics, and Context agents for ClickHouse "
            "with Langfuse tracing."
        ),
        version="0.1.0",
        lifespan=lifespan,
    )

    # ── CORS ─────────────────────────────────────────────────────────────────
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ── Routers ───────────────────────────────────────────────────────────────
    prefix = "/api/v1"
    app.include_router(instrumentation.router, prefix=prefix, tags=["Instrumentation"])
    app.include_router(analytics.router, prefix=prefix, tags=["Analytics"])
    app.include_router(context.router, prefix=prefix, tags=["Context"])
    app.include_router(traces.router, prefix=prefix, tags=["Traces"])

    @app.get("/health", tags=["Health"])
    async def health() -> dict[str, str]:
        return {"status": "ok", "version": "0.1.0"}

    return app


app = create_app()

if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host=settings.APP_HOST,
        port=settings.APP_PORT,
        reload=settings.APP_ENV == "development",
        log_level=settings.LOG_LEVEL.lower(),
    )
