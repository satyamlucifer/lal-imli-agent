"""Preprod gate: add questions, revise schema, or Publish to prod + analytics."""

from __future__ import annotations

import json
from pathlib import Path

import streamlit as st

from lal_imli.contracts import GateDecision
from lal_imli.ui.components.gate import decision_path, write_decision
from lal_imli.ui.components.run_loader import load_latest
from lal_imli.workflow import (
    add_preprod_question,
    latest_stage,
    list_preprod_runs,
    publish,
    revise,
)


def render(spec_id: str) -> None:
    st.subheader("Publish / Gate (preprod → prod)")
    st.caption(
        "Schema sits in **staging** until you Publish. "
        "Add PM questions here or in **Agent chat**, Revise to re-design, then Publish to promote + run analytics."
    )

    preprod = list_preprod_runs(spec_id)
    state = latest_stage(spec_id)
    if state is None:
        st.info("No run yet. Use the **Upload** tab to instrument a spec into staging.")
        return

    st.markdown(f"**Active run:** `{state.run_id}`")
    st.markdown(f"**Stage:** `{state.stage}` · staging `{state.staging_table}` · schema v{state.schema_version}")

    out = Path(state.out_dir)
    ddl = out / "ddl.sql"
    if ddl.exists():
        with st.expander("Staging DDL", expanded=True):
            st.code(ddl.read_text(), language="sql")
    val_path = out / "validation.json"
    if val_path.exists():
        val = json.loads(val_path.read_text())
        ok = not val.get("errors") and all(t.get("passed") for t in val.get("tests") or [])
        st.markdown(f"**Validation:** {'passed' if ok else 'failed'}")
        if val.get("errors"):
            for e in val["errors"][:8]:
                st.write(f"- {e}")

    st.markdown("#### PM questions queued")
    for q in state.extra_questions:
        st.write(f"- {q}")
    new_q = st.text_input("Add a PM question", key=f"pub_q_{state.run_id}")
    if st.button("Queue question", key=f"pub_queue_{state.run_id}"):
        if new_q.strip():
            add_preprod_question(spec_id, new_q, run_id=state.run_id)
            st.success("Queued")
            st.rerun()

    st.markdown(
        f"**Agent chat** — `add question for {spec_id}: …` · `revise {spec_id}` · `publish {spec_id}`"
    )

    c1, c2, c3 = st.columns(3)
    if c1.button("Revise schema (re-instrument)", key=f"pub_revise_{state.run_id}"):
        with st.spinner("Re-designing with queued questions…"):
            try:
                new_state = revise(spec_id, run_id=state.run_id)
                st.success(f"New staging run `{new_state.run_id}`")
                st.rerun()
            except Exception as exc:  # noqa: BLE001
                st.exception(exc)

    if c2.button("Publish to prod + insights", type="primary", key=f"pub_publish_{state.run_id}"):
        with st.spinner("Promoting to prod and running analytics…"):
            try:
                artifacts = publish(spec_id, run_id=state.run_id)
                write_decision(
                    state.run_id,
                    GateDecision(
                        run_id=state.run_id,
                        decision="approve",
                        comment="Published from Streamlit Publish gate",
                        added_questions=state.extra_questions,
                        human_authored=True,
                    ),
                )
                st.success(
                    f"Published · {len(artifacts.insights)} insights · "
                    f"`{decision_path(state.run_id)}`"
                )
                st.rerun()
            except Exception as exc:  # noqa: BLE001
                st.exception(exc)

    if c3.button("Refresh", key=f"pub_refresh_{state.run_id}"):
        st.rerun()

    if state.stage == "published" or (load_latest(spec_id) and latest_stage(spec_id) and latest_stage(spec_id).stage == "published"):
        art = load_latest(spec_id)
        if art and art.insights:
            st.markdown("#### Latest insights")
            for ins in art.insights[:5]:
                st.markdown(f"**{ins.headline}**")
                st.write(ins.so_what)

    if preprod:
        st.caption(f"{len(preprod)} open preprod run(s) for this spec.")
