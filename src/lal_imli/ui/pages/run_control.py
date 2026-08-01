"""OWNER D — run the frozen pipeline from Streamlit with merged LLM runtime env."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import streamlit as st

from lal_imli.ui.components.llm_settings import merged_environ
from lal_imli.ui.components.run_loader import list_runs, list_specs


def _default_specs() -> list[str]:
    known = [
        "01_express_checkout",
        "02_group_family",
        "03_status_sharing",
        "04_abandoned_checkout_recovery",
        "05_instant_forex",
    ]
    on_disk = list_specs()
    return sorted(set(known) | set(on_disk))


def run_pipeline(spec_id: str, auto_approve: bool, timeout_s: float = 600.0) -> tuple[int, str]:
    """Spawn `python -m lal_imli.pipeline`. Returns (returncode, combined output)."""
    cmd = [sys.executable, "-m", "lal_imli.pipeline", "--spec", spec_id]
    if auto_approve:
        cmd.append("--auto-approve")
    env = merged_environ()
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=timeout_s,
        env=env,
        cwd=str(Path.cwd()),
    )
    out = (proc.stdout or "") + (("\n" + proc.stderr) if proc.stderr else "")
    return proc.returncode, out


def render(spec_id: str) -> None:
    st.subheader("Run pipeline")
    specs = _default_specs()
    default_idx = specs.index(spec_id) if spec_id in specs else 0
    chosen = st.selectbox("Spec", specs, index=default_idx, key="run_spec_select")
    auto = st.checkbox("Auto-approve gate", value=True, key="run_auto_approve")
    st.caption("Uses `out/.llm_runtime.env` keys merged into the subprocess environment.")

    if st.button("Run pipeline", type="primary", key="run_pipeline_btn"):
        with st.spinner(f"Running pipeline for {chosen}…"):
            try:
                code, output = run_pipeline(chosen, auto_approve=auto)
            except subprocess.TimeoutExpired:
                st.error("Pipeline timed out.")
                return
            except Exception as exc:  # noqa: BLE001
                st.error(f"Failed to start pipeline: {exc}")
                return
        if code == 0:
            st.success(f"Exit code {code}")
        else:
            st.error(f"Exit code {code}")
        st.code(output[-8000:] if output else "(no output)", language="text")

    runs = list_runs(chosen)
    if runs:
        latest = runs[0]
        st.markdown(f"**Latest run dir:** `out/{chosen}/{latest}`")
        st.caption(f"{len(runs)} run(s) on disk for this spec.")
    else:
        st.info("No runs yet for this spec.")
