"""OWNER D — agent-generated insights panel, with confidence scores."""

from __future__ import annotations

import streamlit as st

from lal_imli.ui.components.run_loader import load_latest


# STUB — OWNER D replaces this with per-insight evidence tables/charts
def render(spec_id: str) -> None:
    st.subheader("Insights")
    artifacts = load_latest(spec_id)
    if artifacts is None:
        st.info(f"No runs yet for {spec_id}. Run `make run SPEC={spec_id} AUTO=1` first.")
        return

    if not artifacts.insights:
        st.warning("No insights produced by the latest run.")
        return

    for ins in artifacts.insights:
        st.markdown(f"### {ins.headline}")
        st.progress(ins.confidence, text=f"confidence: {ins.confidence:.0%}")
        st.write(ins.so_what)
        st.markdown(f"**Action:** {ins.action}")
        if ins.caveats:
            with st.expander("Caveats"):
                for c in ins.caveats:
                    st.write(f"- {c}")
        with st.expander("Evidence"):
            st.table([row.model_dump() for row in ins.evidence])
        st.divider()
