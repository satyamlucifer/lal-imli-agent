"""
Context Agent

Maintains a living context layer that the Instrumentation and Analytics agents
rely on. Responsibilities:
- Load and persist context entries (file-backed for now)
- Auto-update when new tables / columns are added
- Surface contradictions and gaps in the context layer
- Produce a ContextDiff changelog on every update
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import structlog

from app.core.config import settings
from app.core.tracing import span_step, trace_agent
from app.schemas.models import AgentStatus, ContextDiff, ContextEntry

log = structlog.get_logger(__name__)


class ContextStore:
    """Simple file-backed key-value store for the context layer."""

    def __init__(self, path: str) -> None:
        self._path = Path(path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._data: dict[str, dict[str, Any]] = {}
        self._load()

    def _load(self) -> None:
        if self._path.exists():
            with self._path.open() as f:
                self._data = json.load(f)
        else:
            self._data = {}

    def _save(self) -> None:
        with self._path.open("w") as f:
            json.dump(self._data, f, indent=2, default=str)

    def get_all(self) -> list[ContextEntry]:
        return [ContextEntry(**v) for v in self._data.values()]

    def get(self, key: str) -> ContextEntry | None:
        raw = self._data.get(key)
        return ContextEntry(**raw) if raw else None

    def upsert(self, entry: ContextEntry) -> bool:
        """Return True if this was an update (not a new insert)."""
        existed = key in self._data if (key := entry.key) else False
        if existed:
            old = self._data[key]
            entry = entry.model_copy(update={"version": old["version"] + 1})
        self._data[entry.key] = entry.model_dump()
        self._save()
        return existed

    def delete(self, key: str) -> bool:
        if key in self._data:
            del self._data[key]
            self._save()
            return True
        return False

    def as_text(self) -> str:
        """Render the full context layer as a readable text block for LLM prompts."""
        lines = []
        for entry in self.get_all():
            lines.append(f"[{entry.category.upper()}] {entry.key}: {entry.value}")
        return "\n".join(lines)


class ContextAgent:
    """Manages the living context layer and feeds it to other agents."""

    def __init__(self) -> None:
        self._store = ContextStore(settings.CONTEXT_FILE_PATH)

    def get_context_text(self) -> str:
        """Return the full context layer as a plain-text block."""
        return self._store.as_text()

    def get_all_entries(self) -> list[ContextEntry]:
        return self._store.get_all()

    async def update_from_new_table(
        self, table_name: str, ddl: str, rationale: str
    ) -> ContextDiff:
        """
        Called by the Instrumentation Agent after a new table is created.
        Adds or updates context entries describing the table.
        """
        run_id = str(uuid.uuid4())
        log.info("ContextAgent.update_from_new_table", table=table_name)

        with trace_agent("ContextAgent", input={"table": table_name, "run_id": run_id}) as trace:
            with span_step(trace, "upsert_table_context"):
                entry = ContextEntry(
                    key=f"table.{table_name}",
                    value=rationale,
                    category="table",
                    source="InstrumentationAgent",
                    updated_at=datetime.now(timezone.utc),
                )
                was_update = self._store.upsert(entry)

            diff = ContextDiff(
                added=[] if was_update else [entry],
                modified=[entry] if was_update else [],
            )

            # TODO: scan for contradictions with existing context
            with span_step(trace, "contradiction_check"):
                diff.contradictions = self._detect_contradictions(entry)

        return diff

    async def bulk_upsert(self, entries: list[ContextEntry]) -> ContextDiff:
        """Upsert multiple entries at once (e.g., from the base context file)."""
        added, modified = [], []
        for entry in entries:
            was_update = self._store.upsert(entry)
            if was_update:
                modified.append(entry)
            else:
                added.append(entry)
        return ContextDiff(added=added, modified=modified)

    def _detect_contradictions(self, new_entry: ContextEntry) -> list[str]:
        """
        Placeholder contradiction detector.
        TODO: use embeddings / LLM to find semantically conflicting entries.
        """
        contradictions: list[str] = []
        for existing in self._store.get_all():
            if existing.key == new_entry.key:
                continue
            # Naive: flag if same category uses the same key term
            if existing.category == new_entry.category and existing.key in new_entry.value:
                contradictions.append(
                    f"Potential conflict between '{new_entry.key}' and '{existing.key}'"
                )
        return contradictions
