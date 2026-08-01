"""Owner D — LLM settings, run control, chat API, router failover."""

from __future__ import annotations

import threading
import time
from pathlib import Path

import pytest

from lal_imli.contracts import GateDecision, SchemaProposal
from lal_imli.ui.components import gate as gate_mod
from lal_imli.ui.components.gate import request_gate_decision, write_decision
from lal_imli.ui.components.llm_settings import load_runtime_env, merged_environ, save_runtime_env
from lal_imli.ui.components.run_loader import list_runs, list_specs


def test_run_loader_returns_empty_lists_when_out_dir_missing(tmp_path, monkeypatch):
    import lal_imli.ui.components.run_loader as run_loader

    monkeypatch.setattr(run_loader, "OUT_DIR", tmp_path / "does-not-exist")
    assert list_specs() == []
    assert list_runs("01_express_checkout") == []


def test_gate_auto_approve_flags_not_human_authored():
    schema = SchemaProposal(
        version=1,
        ddl="CREATE TABLE t (id String) ENGINE=MergeTree ORDER BY id",
        mapping_sql="INSERT INTO t SELECT 1",
        order_by_reason="r",
    )
    decision = request_gate_decision("run-1", schema, auto_approve=True)
    assert decision.decision == "approve"
    assert decision.human_authored is False


def test_gate_human_path_writes_pending_and_reads_decision(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(gate_mod, "GATE_POLL_TIMEOUT_S", 5.0)
    monkeypatch.setattr(gate_mod, "GATE_POLL_INTERVAL_S", 0.05)

    schema = SchemaProposal(
        version=1,
        ddl="CREATE TABLE t (id String) ENGINE=MergeTree ORDER BY id",
        mapping_sql="INSERT INTO t SELECT 1",
        order_by_reason="r",
    )
    run_id = "01_express_checkout:2026-01-01T00:00:00Z"

    def _decide() -> None:
        time.sleep(0.15)
        write_decision(
            run_id,
            GateDecision(
                run_id=run_id,
                decision="approve",
                comment="ok",
                added_questions=[],
                human_authored=True,
            ),
        )

    threading.Thread(target=_decide, daemon=True).start()
    decision = request_gate_decision(run_id, schema, auto_approve=False)
    assert decision.decision == "approve"
    assert decision.human_authored is True
    assert gate_mod.pending_path(run_id).exists()
    assert gate_mod.decision_path(run_id).exists()


def test_llm_settings_round_trip(tmp_path, monkeypatch):
    path = tmp_path / ".llm_runtime.env"
    monkeypatch.setattr("lal_imli.ui.components.llm_settings.RUNTIME_ENV_PATH", path)
    save_runtime_env(
        {"ANTHROPIC_API_KEY": "sk-test", "LLM_PROVIDER_ORDER": "groq,openai"},
        path=path,
    )
    loaded = load_runtime_env(path)
    assert loaded["ANTHROPIC_API_KEY"] == "sk-test"
    assert loaded["LLM_PROVIDER_ORDER"] == "groq,openai"
    env = merged_environ({"OPENAI_API_KEY": "oai"})
    assert env["OPENAI_API_KEY"] == "oai"


def test_page_modules_import_cleanly():
    from lal_imli.ui.pages import (  # noqa: F401
        context,
        gate,
        insights,
        publish,
        quality,
        run_control,
        schema,
        trace,
        upload,
    )
    assert hasattr(run_control, "run_pipeline")
    assert hasattr(publish, "render")
    assert hasattr(upload, "render")


def test_chat_tools_import():
    from lal_imli.chat.tools import (
        add_question,
        analyze_spec,
        ask_question,
        plan_queries,
        publish_spec,
        revise_schema,
    )

    assert callable(analyze_spec) and callable(ask_question) and callable(plan_queries)
    assert callable(add_question) and callable(publish_spec) and callable(revise_schema)
