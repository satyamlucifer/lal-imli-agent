"""OWNER D — context layer diff / changelog panel: what the Context Agent
added and any contradictions it surfaced, for the selected run.
"""

from __future__ import annotations

import streamlit as st

from lal_imli.ui.components.run_loader import load_latest


# STUB — OWNER D replaces this with a real multi-version changelog (not just latest)
def render(spec_id: str) -> None:
    st.subheader("Context layer diff / changelog")
    artifacts = load_latest(spec_id)
    if artifacts is None:
        st.info(f"No runs yet for {spec_id}. Run `make run SPEC={spec_id} AUTO=1` first.")
        return

    diff = artifacts.context_diff
    col1, col2, col3 = st.columns(3)
    col1.metric("New tables", len(diff.new_tables))
    col2.metric("New metrics", len(diff.new_metrics))
    col3.metric("Open contradictions", sum(1 for c in diff.contradictions if c.status == "open"))

    if diff.contradictions:
        st.markdown("#### Contradictions")
        for c in diff.contradictions:
            severity_icon = {"low": "🟡", "medium": "🟠", "high": "🔴"}.get(c.severity, "⚪")
            with st.expander(f"{severity_icon} {c.claim}"):
                st.caption(c.source_ref)
                st.code(c.evidence_sql, language="sql")
                st.write(c.evidence_result)
                st.caption(f"status: {c.status}")
    else:
        st.success("No open contradictions in this run.")
