"""OWNER D — schema-changes-over-time panel: every SchemaProposal version for
the selected spec, its DDL, and its validation result.
"""

from __future__ import annotations

import streamlit as st

from lal_imli.ui.components.run_loader import list_runs, load_run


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
        with st.expander(
            f"{artifacts.run_id} — schema v{artifacts.schema.version}",
            expanded=run_dir == runs[0],
        ):
            ok = artifacts.validation.ok
            st.markdown(
                f"**Validation:** {'passed' if ok else 'failed'} "
                f"(attempt {artifacts.validation.attempt})"
            )
            if artifacts.validation.errors:
                st.error("Errors")
                for err in artifacts.validation.errors:
                    st.write(f"- {err}")
            if artifacts.validation.tests:
                st.markdown("**Question tests**")
                st.table(
                    [
                        {
                            "question": t.question[:80],
                            "passed": t.passed,
                            "rows": t.rows,
                            "ms": t.ms,
                        }
                        for t in artifacts.validation.tests
                    ]
                )
            st.code(artifacts.schema.ddl, language="sql")
            if artifacts.schema.mv_ddl:
                st.caption("Materialized views")
                for mv in artifacts.schema.mv_ddl:
                    st.code(mv, language="sql")
            st.caption("Rationale")
            st.json(artifacts.schema.rationale)
            st.caption(f"ORDER BY reason: {artifacts.schema.order_by_reason}")
