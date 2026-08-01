"""OWNER D — Streamlit entrypoint. `make ui` runs this.

Renders four panels (schema, insights, context, gate) for whichever spec has
runs under out/. If out/ is empty (nobody has run the pipeline yet), each panel
says so instead of crashing — the UI must boot even before the first `make run`.
"""

from __future__ import annotations

import streamlit as st

from lal_imli.ui.components.run_loader import list_specs
from lal_imli.ui.pages import context, gate, insights, schema

st.set_page_config(page_title="lal_imli — Atlys agentic analytics", layout="wide")

st.title("lal_imli — agentic analytics on ClickHouse")
st.caption("Instrumentation · Analytics · Context · Approval gate — Click-a-thon 2026, Atlys track")

specs = list_specs()
if not specs:
    st.warning(
        "No runs found under `out/`. Run `make run SPEC=01_express_checkout AUTO=1` first, "
        "then reload this page."
    )
    spec_id = st.text_input("Spec id (once you've run the pipeline)", value="01_express_checkout")
else:
    spec_id = st.sidebar.selectbox("Spec", specs, index=0)

tab_schema, tab_insights, tab_context, tab_gate = st.tabs(
    ["Schema", "Insights", "Context diff", "Approval gate"]
)

with tab_schema:
    schema.render(spec_id)
with tab_insights:
    insights.render(spec_id)
with tab_context:
    context.render(spec_id)
with tab_gate:
    gate.render(spec_id)
