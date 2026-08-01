"""OWNER D — the approval-gate panel: shows pending / latest schema and lets a
human approve or revise. Writes gate_decision.json for components/gate.py to pick up.
"""

from __future__ import annotations

import json
from pathlib import Path

import streamlit as st

from lal_imli.contracts import GateDecision
from lal_imli.ui.components.gate import decision_path, pending_path, write_decision
from lal_imli.ui.components.run_loader import list_runs, load_latest


def _find_pending_for_spec(spec_id: str) -> tuple[str, dict] | None:
    """Return (run_id, pending payload) for the newest pending gate under this spec."""
    root = Path("out") / spec_id
    if not root.exists():
        return None
    candidates: list[tuple[float, str, dict]] = []
    for run_dir in root.iterdir():
        if not run_dir.is_dir():
            continue
        pending = run_dir / "gate_pending.json"
        if not pending.exists():
            continue
        decision = run_dir / "gate_decision.json"
        if decision.exists():
            continue
        try:
            payload = json.loads(pending.read_text())
        except json.JSONDecodeError:
            continue
        run_id = str(payload.get("run_id") or "")
        if not run_id:
            continue
        candidates.append((pending.stat().st_mtime, run_id, payload))
    if not candidates:
        return None
    candidates.sort(key=lambda x: x[0], reverse=True)
    return candidates[0][1], candidates[0][2]


def render(spec_id: str) -> None:
    st.subheader("Approval gate")

    pending = _find_pending_for_spec(spec_id)
    artifacts = load_latest(spec_id)

    if pending is not None:
        run_id, payload = pending
        st.warning(f"Decision required for run `{run_id}`")
        st.markdown(f"**Schema version:** {payload.get('schema_version', '?')}")
        st.code(payload.get("ddl") or "-- no ddl", language="sql")
        if payload.get("order_by_reason"):
            st.caption(payload["order_by_reason"])

        comment = st.text_area("Comment", value="", key=f"legacy_gate_comment_{run_id}")
        extra = st.text_input(
            "Added PM questions (comma-separated)",
            value="",
            key=f"legacy_gate_qs_{run_id}",
        )
        col_a, col_r = st.columns(2)
        if col_a.button("Approve", type="primary", key=f"legacy_approve_{run_id}"):
            questions = [q.strip() for q in extra.split(",") if q.strip()]
            decision = GateDecision(
                run_id=run_id,
                decision="approve",
                comment=comment or "Approved in Streamlit UI",
                added_questions=questions,
                human_authored=True,
            )
            write_decision(run_id, decision)
            st.success(f"Wrote approve → {decision_path(run_id)}")
            st.rerun()
        if col_r.button("Revise", key=f"legacy_revise_{run_id}"):
            questions = [q.strip() for q in extra.split(",") if q.strip()]
            decision = GateDecision(
                run_id=run_id,
                decision="revise",
                comment=comment or "Revise requested in Streamlit UI",
                added_questions=questions,
                human_authored=True,
            )
            write_decision(run_id, decision)
            st.warning(f"Wrote revise → {decision_path(run_id)}")
            st.rerun()
        return

    if artifacts is None:
        st.info(
            f"No pending gate and no completed runs for {spec_id}. "
            f"Run `make run SPEC={spec_id}` (without AUTO=1) while this tab is open."
        )
        return

    st.markdown(f"**Latest completed run:** `{artifacts.run_id}`")
    st.markdown(f"**Schema version:** {artifacts.schema.version}")
    st.code(artifacts.schema.ddl, language="sql")
    pending_file = pending_path(artifacts.run_id)
    if pending_file.exists():
        st.caption(f"Pending file present: `{pending_file}`")
    else:
        st.caption("No pending gate — latest run was likely auto-approved.")
    runs = list_runs(spec_id)
    st.caption(f"{len(runs)} run(s) on disk for this spec.")
