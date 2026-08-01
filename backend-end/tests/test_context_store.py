"""
Basic smoke tests for the Context Agent store.
Run with: pytest tests/
"""

import json
import tempfile
from pathlib import Path

import pytest

from app.agents.context_agent import ContextStore
from app.schemas.models import ContextEntry


@pytest.fixture
def store(tmp_path: Path) -> ContextStore:
    return ContextStore(str(tmp_path / "context.json"))


def test_upsert_new_entry(store: ContextStore) -> None:
    entry = ContextEntry(key="test.key", value="test value", category="metric", source="test")
    was_update = store.upsert(entry)
    assert not was_update
    assert store.get("test.key") is not None


def test_upsert_existing_increments_version(store: ContextStore) -> None:
    entry = ContextEntry(key="test.key", value="v1", category="metric", source="test")
    store.upsert(entry)
    entry2 = ContextEntry(key="test.key", value="v2", category="metric", source="test")
    was_update = store.upsert(entry2)
    assert was_update
    fetched = store.get("test.key")
    assert fetched is not None
    assert fetched.version == 2
    assert fetched.value == "v2"


def test_delete(store: ContextStore) -> None:
    entry = ContextEntry(key="to.delete", value="bye", category="entity", source="test")
    store.upsert(entry)
    assert store.delete("to.delete")
    assert store.get("to.delete") is None


def test_as_text(store: ContextStore) -> None:
    store.upsert(ContextEntry(key="a", value="alpha", category="metric", source="test"))
    store.upsert(ContextEntry(key="b", value="beta", category="entity", source="test"))
    text = store.as_text()
    assert "alpha" in text
    assert "beta" in text
