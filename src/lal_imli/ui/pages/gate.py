"""OWNER D — the approval-gate panel: shows the latest run's schema proposal
and (in the real implementation) lets a human approve/revise before promotion.

The stub pipeline (ui/components/gate.py) auto-approves today, so this panel is
currently read-only. Owner D wires the real block-and-wait interaction here and
in components/gate.py together.
"""

from __future__ import annotations

import streamlit as st

from lal_imli.ui.components.run_loader import load_latest


# STUB — OWNER D replaces this with a real approve/revise form wired to gate.request_gate_decision
def render(spec_id: str) -> None:
    st.subheader("Approval gate")
    artifacts = load_latest(spec_id)
    if artifacts is None:
        st.info(f"No runs yet for {spec_id}. Run `make run SPEC={spec_id} AUTO=1` first.")
        return

    st.markdown(f"**Run:** `{artifacts.run_id}`")
    st.markdown(f"**Schema version:** {artifacts.schema.version}")
    st.code(artifacts.schema.ddl, language="sql")
    st.caption("This run was auto-approved by the current gate stub — see ui/components/gate.py.")
    st.button("Approve (stub — not yet wired)", disabled=True)
    st.button("Revise (stub — not yet wired)", disabled=True)
