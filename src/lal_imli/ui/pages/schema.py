"""OWNER D — schema-changes-over-time panel: every SchemaProposal version for
the selected spec, its DDL, and its validation result.
"""

from __future__ import annotations

import streamlit as st

from lal_imli.ui.components.run_loader import list_runs, load_run


# STUB — OWNER D replaces this with richer diffing (column-level DDL diff between versions)
def render(spec_id: str) -> None:
    st.subheader("Schema changes over time")
    runs = list_runs(spec_id)
    if not runs:
        st.info(f"No runs yet for {spec_id}. Run `make run SPEC={spec_id} AUTO=1` first.")
        return

    for run_dir in runs:
        artifacts = load_run(spec_id, run_dir)
        if artifacts is None:
            continue
        with st.expander(f"{artifacts.run_id} — schema v{artifacts.schema.version}", expanded=run_dir == runs[0]):
            ok = artifacts.validation.ok
            st.markdown(f"**Validation:** {'✅ passed' if ok else '❌ failed'} (attempt {artifacts.validation.attempt})")
            st.code(artifacts.schema.ddl, language="sql")
            if artifacts.schema.mv_ddl:
                st.caption("Materialized views")
                for mv in artifacts.schema.mv_ddl:
                    st.code(mv, language="sql")
            st.caption("Rationale")
            st.json(artifacts.schema.rationale)
