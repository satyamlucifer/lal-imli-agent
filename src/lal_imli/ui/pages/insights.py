"""OWNER D — agent-generated insights panel, with confidence scores and evidence."""

from __future__ import annotations

import streamlit as st

from lal_imli.ui.components.run_loader import load_latest


def render(spec_id: str) -> None:
    st.subheader("Insights")
    artifacts = load_latest(spec_id)
    if artifacts is None:
        st.info(f"No runs yet for {spec_id}. Run `make run SPEC={spec_id} AUTO=1` first.")
        return

    if not artifacts.insights:
        st.warning("No insights produced by the latest run.")
        return

    st.caption(f"Run `{artifacts.run_id}` · trace: {artifacts.trace_url or '(none)'}")

    for ins in artifacts.insights:
        st.markdown(f"### {ins.headline}")
        st.progress(ins.confidence, text=f"confidence: {ins.confidence:.0%}")
        st.write(ins.so_what)
        st.markdown(f"**Action:** {ins.action}")
        if ins.caveats:
            with st.expander("Caveats"):
                for c in ins.caveats:
                    st.write(f"- {c}")
        with st.expander("Evidence", expanded=True):
            if not ins.evidence:
                st.write("_No evidence rows._")
            else:
                st.dataframe(
                    [
                        {
                            "dimension": e.dimension,
                            "segment": e.segment,
                            "metric": e.metric,
                            "value": e.value,
                            "baseline": e.baseline,
                            "p_value": e.p_value,
                            "n": e.n,
                            "query_id": e.query_id,
                        }
                        for e in ins.evidence
                    ],
                    use_container_width=True,
                )
        if ins.query_ids:
            st.caption("Query ids: " + ", ".join(ins.query_ids))
        st.divider()
