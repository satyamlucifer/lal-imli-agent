"""
Langfuse tracing utilities.

Wrap LLM calls and agent steps with trace/span context so every decision
is observable in the Langfuse UI.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Generator

import structlog

from app.core.config import settings

log = structlog.get_logger(__name__)

# Lazy import — Langfuse is optional in local dev if keys are missing
_langfuse: Any = None


def _get_langfuse() -> Any:
    global _langfuse
    if _langfuse is None and settings.LANGFUSE_SECRET_KEY:
        from langfuse import Langfuse  # type: ignore[import-untyped]

        _langfuse = Langfuse(
            secret_key=settings.LANGFUSE_SECRET_KEY,
            public_key=settings.LANGFUSE_PUBLIC_KEY,
            host=settings.LANGFUSE_HOST,
        )
    return _langfuse


@contextmanager
def trace_agent(
    name: str,
    input: dict[str, Any] | None = None,
    metadata: dict[str, Any] | None = None,
) -> Generator[Any, None, None]:
    """Context manager that wraps an agent run in a Langfuse trace."""
    lf = _get_langfuse()
    if lf is None:
        log.warning("Langfuse not configured — tracing disabled")
        yield None
        return

    trace = lf.trace(name=name, input=input or {}, metadata=metadata or {})
    try:
        yield trace
    except Exception as exc:
        trace.update(output={"error": str(exc)}, level="ERROR")
        raise
    finally:
        lf.flush()


@contextmanager
def span_step(
    trace: Any,
    name: str,
    input: dict[str, Any] | None = None,
) -> Generator[Any, None, None]:
    """Context manager for a single step/span inside a trace."""
    if trace is None:
        yield None
        return

    span = trace.span(name=name, input=input or {})
    try:
        yield span
    except Exception as exc:
        span.update(output={"error": str(exc)}, level="ERROR")
        raise
    finally:
        span.end()
