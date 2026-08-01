"""OWNER D — context layer diff / changelog panel."""

from __future__ import annotations

import streamlit as st

from lal_imli.ui.components.run_loader import load_latest


def render(spec_id: str) -> None:
    st.subheader("Context layer diff / changelog")
    artifacts = load_latest(spec_id)
    if artifacts is None:
        st.info(f"No runs yet for {spec_id}. Run `make run SPEC={spec_id} AUTO=1` first.")
        return

    diff = artifacts.context_diff
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("New tables", len(diff.new_tables))
    col2.metric("New metrics", len(diff.new_metrics))
    col3.metric("New entities", len(diff.new_entities))
    col4.metric("Open contradictions", sum(1 for c in diff.contradictions if c.status == "open"))

    if diff.new_tables:
        st.markdown("**New tables**")
        for t in diff.new_tables:
            st.write(f"- `{t}`")
    if diff.new_metrics:
        st.markdown("**New metrics**")
        for m in diff.new_metrics:
            st.write(f"- `{m}`")
    if diff.new_entities:
        st.markdown("**New entities**")
        for e in diff.new_entities:
            st.write(f"- {e}")

    if diff.contradictions:
        st.markdown("#### Contradictions")
        for c in diff.contradictions:
            with st.expander(f"[{c.severity}] {c.claim}"):
                st.caption(f"{c.source_ref} · status: {c.status}")
                st.code(c.evidence_sql, language="sql")
                st.write(c.evidence_result)
    else:
        st.success("No open contradictions in this run.")
