"""OWNER D — quality report panel from the latest RunArtifacts."""

from __future__ import annotations

import streamlit as st

from lal_imli.ui.components.run_loader import load_latest


def render(spec_id: str) -> None:
    st.subheader("Quality / quarantine")
    artifacts = load_latest(spec_id)
    if artifacts is None:
        st.info(f"No runs yet for {spec_id}. Use the Run tab or `make run`.")
        return

    q = artifacts.quality
    c1, c2, c3 = st.columns(3)
    c1.metric("Total rows", q.total_rows)
    c2.metric("Accepted", q.accepted)
    c3.metric("Quarantined", q.quarantined)

    if q.by_rule:
        st.markdown("**By rule**")
        st.table([{"rule": k, "count": v} for k, v in q.by_rule.items()])
    if q.notes:
        st.markdown("**Notes**")
        for n in q.notes:
            st.write(f"- {n}")
