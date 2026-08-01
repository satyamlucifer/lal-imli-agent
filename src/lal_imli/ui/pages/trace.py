"""OWNER D — trace / run metadata panel."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from lal_imli.ui.components.run_loader import list_runs, load_latest, load_run


def render(spec_id: str) -> None:
    st.subheader("Trace / run meta")
    artifacts = load_latest(spec_id)
    if artifacts is None:
        st.info(f"No runs yet for {spec_id}.")
        return

    st.markdown(f"**Run id:** `{artifacts.run_id}`")
    st.markdown(f"**Out dir:** `{artifacts.out_dir}`")
    if artifacts.trace_url:
        st.markdown(f"**Langfuse:** [{artifacts.trace_url}]({artifacts.trace_url})")
    else:
        st.caption("No Langfuse trace URL (tracing not configured or stubbed).")

    st.markdown(
        f"**Validation:** attempt {artifacts.validation.attempt} · "
        f"staging `{artifacts.validation.staging_table}` · "
        f"{'ok' if artifacts.validation.ok else 'failed'}"
    )
    st.markdown(f"**Insights:** {len(artifacts.insights)}")
    st.markdown(f"**Contradictions:** {len(artifacts.context_diff.contradictions)}")

    # Raw trace_url.txt if present
    out = Path(artifacts.out_dir)
    trace_file = out / "trace_url.txt"
    if trace_file.exists():
        st.code(trace_file.read_text().strip() or "(empty)", language="text")

    runs = list_runs(spec_id)
    if len(runs) > 1:
        st.markdown("#### Prior runs")
        for run_dir in runs[1:6]:
            art = load_run(spec_id, run_dir)
            if art is None:
                continue
            st.write(f"- `{art.run_id}` · insights={len(art.insights)} · {art.trace_url or 'no trace'}")
