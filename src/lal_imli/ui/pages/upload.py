"""Upload spec.md + events.ndjson, then instrument → preprod (staging)."""

from __future__ import annotations

import re

import streamlit as st

from lal_imli.workflow import instrument, latest_stage, load_spec_bundle, save_upload, upload_dir


def _slugify(name: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9_]+", "_", name.strip().lower()).strip("_")
    return s or "custom_spec"


def render(spec_id: str) -> None:
    st.subheader("Upload & instrument (preprod)")
    st.caption(
        "Upload `spec.md` (business overview + PM questions) and `events.ndjson`. "
        "Agent A lands into ClickHouse **raw**; Agent B designs/validates into **staging** "
        "(preprod). Nothing goes to prod until you **Publish**."
    )

    col1, col2 = st.columns(2)
    with col1:
        spec_file = st.file_uploader("spec.md", type=["md", "txt"], key="upload_spec_md")
    with col2:
        events_file = st.file_uploader("events.ndjson", type=["ndjson", "json", "jsonl", "txt"], key="upload_events")

    custom_id = st.text_input(
        "Spec id (directory name)",
        value=spec_id if spec_id else "01_express_checkout",
        key="upload_spec_id",
        help="e.g. 01_express_checkout or my_feature",
    )
    feature_name = st.text_input("Feature display name", value="", key="upload_feature_name")

    use_atlys = st.checkbox(
        "Or use bundled Atlys package (no upload)",
        value=not (spec_file and events_file),
        key="upload_use_atlys",
    )

    if st.button("1 · Save upload & instrument to staging", type="primary", key="btn_instrument"):
        sid = _slugify(custom_id) if custom_id else "custom_spec"
        try:
            if use_atlys and not (spec_file and events_file):
                bundle = load_spec_bundle(sid)
                if not __import__("pathlib").Path(bundle.events_path).exists():
                    st.error(f"Atlys spec not found for {sid}. Upload files or fix ATLYS_PACKAGE_DIR.")
                    return
            else:
                if not spec_file or not events_file:
                    st.error("Provide both spec.md and events.ndjson, or check Atlys fallback.")
                    return
                save_upload(
                    sid,
                    spec_md=spec_file.getvalue(),
                    events_ndjson=events_file.getvalue(),
                    feature_name=feature_name or None,
                )
                st.success(f"Saved → {upload_dir(sid)}")

            with st.spinner("Landing to raw + designing staging schema (may take a minute)…"):
                state = instrument(sid)
            st.success(
                f"Preprod ready · run `{state.run_id}` · staging `{state.staging_table}` · "
                f"schema v{state.schema_version}"
            )
            st.info("Next: **Agent chat** or **Publish / Gate** to add PM questions, then Publish to prod.")
            st.session_state["active_spec_id"] = sid
        except Exception as exc:  # noqa: BLE001
            st.exception(exc)

    st.divider()
    st.markdown("### Current preprod status")
    sid = st.session_state.get("active_spec_id") or custom_id or spec_id
    state = latest_stage(sid) if sid else None
    if state is None:
        st.write("No staged run yet.")
    else:
        st.json(state.to_dict())

    st.markdown(
        f"Use the **Agent chat** tab — e.g. `add question for {sid}: …` or `publish {sid}`"
    )
