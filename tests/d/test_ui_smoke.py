"""Owner D smoke tests — replace/extend freely, this is your directory.

Doesn't launch Streamlit (that's what `make ui` + manual check is for); just
verifies the page/component modules import cleanly and the gate stub behaves.
"""

from __future__ import annotations

from lal_imli.contracts import SchemaProposal
from lal_imli.ui.components.gate import request_gate_decision
from lal_imli.ui.components.run_loader import list_runs, list_specs


def test_run_loader_returns_empty_lists_when_out_dir_missing(tmp_path, monkeypatch):
    import lal_imli.ui.components.run_loader as run_loader

    monkeypatch.setattr(run_loader, "OUT_DIR", tmp_path / "does-not-exist")
    assert list_specs() == []
    assert list_runs("01_express_checkout") == []


def test_gate_stub_always_approves_and_flags_not_human_authored():
    schema = SchemaProposal(version=1, ddl="CREATE TABLE t (id String) ENGINE=MergeTree ORDER BY id",
                             mapping_sql="INSERT INTO t SELECT 1", order_by_reason="r")
    decision = request_gate_decision("run-1", schema, auto_approve=True)
    assert decision.decision == "approve"
    assert decision.human_authored is False


def test_page_modules_import_cleanly():
    from lal_imli.ui.pages import context, gate, insights, schema  # noqa: F401
