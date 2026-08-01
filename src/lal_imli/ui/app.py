"""OWNER D — Streamlit ops + in-app agent chat (everything via `make ui`)."""

from __future__ import annotations

import streamlit as st

from lal_imli.ui.components.llm_settings import render_sidebar
from lal_imli.ui.components.run_loader import list_specs
from lal_imli.ui.pages import (
    chat,
    context,
    gate,
    insights,
    publish,
    quality,
    run_control,
    schema,
    trace,
    upload,
)
from lal_imli.workflow import UPLOADS_ROOT, latest_stage

st.set_page_config(page_title="lal_imli — Atlys agentic analytics", layout="wide")

st.title("lal_imli — product console")
st.caption(
    "One UI (`make ui`): upload → instrument → chat / gate → publish → insights. "
    "Agent chat is built in — no separate LibreChat window required."
)

with st.expander("What each tab does", expanded=False):
    st.markdown(
        """
| Tab | What you’ll see / do | Based on |
|-----|----------------------|----------|
| **Agent chat** | Talk to the agent: queue PM questions, revise, publish, ask analytics | Same tools as LibreChat / chat API (`chat.agent`) |
| **Upload** | Drop `events.ndjson` + `spec.md`, run **Instrument** (raw → staging only) | `workflow.save_upload` + `workflow.instrument` |
| **Publish / Gate** | Review staging schema, queued questions, **Revise** or **Publish** to prod | `workflow` stage files + promote + C analytics |
| **Schema** | Latest schema / mapping / SQL from the run | Artifacts under `out/runs/<run_id>/` |
| **Insights** | Post-publish findings + query evidence | C synthesizer / `insights.md` |
| **Context** | Spec + prior decisions for the agent | Context store / run context |
| **Quality** | Landing / promote quality reports | A quality artifacts |
| **Trace** | Langfuse / pipeline trace links | Trace artifacts when enabled |
| **Classic run** | One-shot frozen `pipeline.py` (auto-promote after gate) | Legacy E2E path |
| **Legacy gate** | Old approve/reject files for classic runs | `gate` pending/decision files |
        """
    )

render_sidebar()

upload_specs = sorted(p.name for p in UPLOADS_ROOT.iterdir() if p.is_dir()) if UPLOADS_ROOT.exists() else []
disk_specs = list_specs()
known = [
    "01_express_checkout",
    "02_group_family",
    "03_status_sharing",
    "04_abandoned_checkout_recovery",
    "05_instant_forex",
]
all_specs = sorted(set(known) | set(disk_specs) | set(upload_specs))
default_spec = st.session_state.get("active_spec_id") or (all_specs[0] if all_specs else "01_express_checkout")
if default_spec not in all_specs:
    all_specs = [default_spec] + all_specs

spec_id = st.sidebar.selectbox(
    "Spec",
    options=all_specs,
    index=all_specs.index(default_spec) if default_spec in all_specs else 0,
)
spec_id = st.sidebar.text_input("Or type spec id", value=spec_id)
st.session_state["active_spec_id"] = spec_id

stage = latest_stage(spec_id)
if stage:
    st.sidebar.info(f"Stage: **{stage.stage}**\n\n`{stage.run_id}`")
else:
    st.sidebar.caption("No staged run yet — start on Upload.")

(
    tab_chat,
    tab_upload,
    tab_publish,
    tab_schema,
    tab_insights,
    tab_context,
    tab_quality,
    tab_trace,
    tab_run,
    tab_gate,
) = st.tabs(
    [
        "Agent chat",
        "Upload",
        "Publish / Gate",
        "Schema",
        "Insights",
        "Context",
        "Quality",
        "Trace",
        "Classic run",
        "Legacy gate",
    ]
)

with tab_chat:
    chat.render(spec_id)
with tab_upload:
    st.caption("**Upload** — save events + product spec, then Instrument into ClickHouse staging (no prod yet).")
    upload.render(spec_id)
with tab_publish:
    st.caption("**Publish / Gate** — PM review of staging; queue questions via chat; Revise or Publish to prod + analytics.")
    publish.render(spec_id)
with tab_schema:
    st.caption("**Schema** — designed staging/prod table mapping and DDL from the latest run.")
    schema.render(spec_id)
with tab_insights:
    st.caption("**Insights** — analytics findings after publish (or classic run).")
    insights.render(spec_id)
with tab_context:
    st.caption("**Context** — stored product/spec context the agent uses.")
    context.render(spec_id)
with tab_quality:
    st.caption("**Quality** — row counts, nulls, and land/promote checks.")
    quality.render(spec_id)
with tab_trace:
    st.caption("**Trace** — observability / Langfuse links for the run.")
    trace.render(spec_id)
with tab_run:
    st.caption("**Classic run** — frozen one-shot `pipeline.py` (lands, gates, promotes automatically).")
    run_control.render(spec_id)
with tab_gate:
    st.caption("**Legacy gate** — approve/reject for classic pipeline runs only.")
    gate.render(spec_id)
