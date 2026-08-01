"""FROZEN — Langfuse tracing plumbing shared by every agent.

- `new_run(spec_id)` mints a run_id and opens the trace for the whole pipeline run.
- `@traced(name, kind)` wraps a function in a Langfuse span nested under the
  current run's trace, via a contextvar so nested calls attach correctly without
  threading a client through every function signature.
- `gate_span(decision)` records a human (or auto) approval decision inside the
  SAME trace — a send-back re-enters as `attempt=N` on that trace, never a new one.
- `stamp_context_version(version)` attaches `context_pack_version` to the current
  span, so any judge can see which context snapshot an LLM call reasoned from.

If Langfuse isn't configured (no keys in .env), every function here degrades to a
no-op that still returns sensible values — so `make run` works offline.
"""

from __future__ import annotations

import functools
import os
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any, Literal, ParamSpec, TypeVar

from lal_imli.config import get_settings

P = ParamSpec("P")
R = TypeVar("R")

_current_trace_id: ContextVar[str | None] = ContextVar("_current_trace_id", default=None)
_current_run_id: ContextVar[str | None] = ContextVar("_current_run_id", default=None)
_trace_recorded: ContextVar[bool] = ContextVar("_trace_recorded", default=False)

_langfuse_client: Any = None
_langfuse_checked = False


def _get_client() -> Any:
    """Lazily construct the Langfuse client. Returns None if unconfigured/unreachable."""
    global _langfuse_client, _langfuse_checked
    if _langfuse_checked:
        return _langfuse_client
    _langfuse_checked = True
    settings = get_settings()
    if not settings.langfuse_public_key or not settings.langfuse_secret_key:
        _langfuse_client = None
        return None
    try:
        from langfuse import Langfuse

        _langfuse_client = Langfuse(
            public_key=settings.langfuse_public_key,
            secret_key=settings.langfuse_secret_key,
            host=settings.langfuse_host,
        )
    except Exception:  # noqa: BLE001 — tracing must never take the pipeline down
        _langfuse_client = None
    return _langfuse_client


def new_run(spec_id: str) -> str:
    """Mint a run_id and open the trace for a full pipeline run.

    run_id format: '<spec_id>:<utc_iso>'. Sets the contextvars so every @traced
    call for the rest of this run attaches to the same Langfuse trace.
    """
    run_id = f"{spec_id}:{datetime.now(UTC).isoformat(timespec='seconds')}"
    trace_id = str(uuid.uuid4())
    _current_run_id.set(run_id)
    _current_trace_id.set(trace_id)
    _trace_recorded.set(False)

    client = _get_client()
    if client is not None:
        try:
            client.trace(id=trace_id, name=f"pipeline:{spec_id}", metadata={"run_id": run_id, "spec_id": spec_id})
            _trace_recorded.set(True)
        except Exception:  # noqa: BLE001 — Langfuse unreachable/misconfigured; trace_url() reflects that
            pass
    return run_id


def current_run_id() -> str | None:
    return _current_run_id.get()


def trace_url() -> str:
    """Best-effort URL for the current trace, for RunArtifacts.trace_url.

    Empty string if Langfuse isn't configured/reachable — a fabricated URL to a
    trace that was never actually recorded would be worse than none, especially
    given "no trace, no credit" for the sixth-spec deliverable.
    """
    if not _trace_recorded.get():
        return ""
    settings = get_settings()
    trace_id = _current_trace_id.get()
    if trace_id is None:
        return ""
    return f"{settings.langfuse_host}/trace/{trace_id}"


def traced(name: str, kind: Literal["agent", "llm", "sql", "tool"] = "tool"):
    """Decorator: wrap a function call in a Langfuse span nested under the run's trace.

    Usage:
        @traced("instrumentation.design_schema", kind="llm")
        def design(profile: ProfileResult, context: ContextPack) -> SchemaProposal: ...
    """

    def decorator(fn: Any) -> Any:
        @functools.wraps(fn)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            client = _get_client()
            trace_id = _current_trace_id.get()
            started = datetime.now(UTC)
            span = None
            if client is not None and trace_id is not None:
                try:
                    span = client.span(trace_id=trace_id, name=name, metadata={"kind": kind})
                except Exception:  # noqa: BLE001
                    span = None
            try:
                result = fn(*args, **kwargs)
            except Exception as exc:
                if span is not None:
                    try:
                        span.end(level="ERROR", status_message=str(exc))
                    except Exception:  # noqa: BLE001
                        pass
                raise
            else:
                if span is not None:
                    try:
                        span.end(metadata={"elapsed_ms": (datetime.now(UTC) - started).total_seconds() * 1000})
                    except Exception:  # noqa: BLE001
                        pass
                return result

        wrapper.__wrapped_kind__ = kind  # type: ignore[attr-defined]
        return wrapper

    return decorator


def stamp_context_version(version: int) -> None:
    """Attach the context pack version to the current span/trace, for judge visibility."""
    client = _get_client()
    trace_id = _current_trace_id.get()
    if client is None or trace_id is None:
        return
    try:
        client.trace(id=trace_id, metadata={"context_pack_version": version})
    except Exception:  # noqa: BLE001
        pass


@contextmanager
def gate_span(decision: Literal["approve", "revise"]):
    """Record a human-in-the-loop approval decision inside the run's trace.

    A 'revise' send-back must land as attempt N+1 on the SAME trace, never a new
    one — the contextvars already guarantee that since we never call new_run()
    again for a retry. Callers just wrap the gate interaction:

        with gate_span("approve") as span_meta:
            span_meta["comment"] = "looks good"
    """
    client = _get_client()
    trace_id = _current_trace_id.get()
    meta: dict[str, Any] = {"decision": decision, "auto": bool(os.environ.get("AUTO_APPROVE"))}
    span = None
    if client is not None and trace_id is not None:
        try:
            span = client.span(trace_id=trace_id, name="gate", metadata=meta)
        except Exception:  # noqa: BLE001
            span = None
    try:
        yield meta
    finally:
        if span is not None:
            try:
                span.end(metadata=meta)
            except Exception:  # noqa: BLE001
                pass
