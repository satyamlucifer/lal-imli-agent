"""OWNER D — the approval-gate component, shared between the Streamlit UI and
pipeline.py's headless (--auto-approve) path so both run the exact same code
(and land in the exact same trace — see tracing.gate_span's docstring).

When not auto-approving, writes gate_pending.json and polls for gate_decision.json
written by the Streamlit gate panel after a human clicks approve/revise.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

from lal_imli.contracts import GateDecision, SchemaProposal
from lal_imli.tracing import gate_span

# Seconds to wait for a human decision before failing clearly.
GATE_POLL_TIMEOUT_S = float(os.environ.get("GATE_POLL_TIMEOUT_S", "600"))
GATE_POLL_INTERVAL_S = float(os.environ.get("GATE_POLL_INTERVAL_S", "1.0"))


def _run_out_dir(run_id: str) -> Path:
    """Map run_id `<spec>:<utc_iso>` → `out/<spec>/<spec>_<utc_iso>/` (pipeline dir name)."""
    if ":" not in run_id:
        return Path("out") / "_unknown" / run_id.replace(":", "_")
    spec_id, _, rest = run_id.partition(":")
    safe = run_id.replace(":", "_")
    return Path("out") / spec_id / safe


def pending_path(run_id: str) -> Path:
    return _run_out_dir(run_id) / "gate_pending.json"


def decision_path(run_id: str) -> Path:
    return _run_out_dir(run_id) / "gate_decision.json"


def write_pending(run_id: str, schema: SchemaProposal) -> Path:
    path = pending_path(run_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "run_id": run_id,
        "schema_version": schema.version,
        "ddl": schema.ddl,
        "order_by_reason": schema.order_by_reason,
        "rationale": schema.rationale,
        "status": "pending",
    }
    path.write_text(json.dumps(payload, indent=2))
    # Clear any stale decision from a prior attempt.
    dec = decision_path(run_id)
    if dec.exists():
        dec.unlink()
    return path


def write_decision(run_id: str, decision: GateDecision) -> Path:
    path = decision_path(run_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(decision.model_dump_json(indent=2))
    return path


def _wait_for_decision(run_id: str, timeout_s: float) -> GateDecision:
    path = decision_path(run_id)
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if path.exists():
            data = json.loads(path.read_text())
            return GateDecision.model_validate(data)
        time.sleep(GATE_POLL_INTERVAL_S)
    raise TimeoutError(
        f"Timed out after {timeout_s:.0f}s waiting for gate decision at {path}. "
        "Open the Streamlit Approval gate tab and click Approve or Revise."
    )


def request_gate_decision(run_id: str, schema: SchemaProposal, auto_approve: bool) -> GateDecision:
    """Request a gate decision for a schema proposal.

    auto_approve=True → immediate approve (human_authored=False).
    auto_approve=False → write pending file, block until UI writes a decision.
    """
    if auto_approve:
        with gate_span("approve") as meta:
            decision = GateDecision(
                run_id=run_id,
                decision="approve",
                comment="Auto-approved (auto_approve=True).",
                added_questions=[],
                human_authored=False,
            )
            meta["schema_version"] = schema.version
            meta["human_authored"] = False
        return decision

    write_pending(run_id, schema)
    decision = _wait_for_decision(run_id, GATE_POLL_TIMEOUT_S)
    with gate_span(decision.decision) as meta:
        meta["schema_version"] = schema.version
        meta["human_authored"] = True
        meta["comment"] = decision.comment
    # Ensure flag is true for human path even if the UI forgot.
    if not decision.human_authored:
        decision = decision.model_copy(update={"human_authored": True})
    return decision
