"""In-app agent chat (LibreChat brain) — no separate Docker UI required."""

from __future__ import annotations

import streamlit as st

from lal_imli.chat.agent import agent_reply
from lal_imli.ui.components.llm_settings import apply_runtime_to_environ
from lal_imli.workflow import latest_stage


def render(spec_id: str) -> None:
    st.subheader("Agent chat")
    st.markdown(
        """
Built into **`make ui`** — same tools as LibreChat (preprod questions, revise, publish, analytics).

**Try:**
- `preprod status`
- `add question for {spec}: does OTP drop after A/B?`
- `revise {spec}` / `publish {spec}`
- `analyze {spec}` or any natural-language question after publish
        """.replace("{spec}", spec_id)
    )

    stage = latest_stage(spec_id)
    if stage:
        st.info(f"Active stage for `{spec_id}`: **{stage.stage}** · run `{stage.run_id}`")
    else:
        st.warning(f"No staged run for `{spec_id}` yet — use **Upload** first, then come back here.")

    key = f"chat_msgs_{spec_id}"
    if key not in st.session_state:
        st.session_state[key] = [
            {
                "role": "assistant",
                "content": (
                    f"Hi — I'm the lal_imli agent for **{spec_id}**. "
                    "Ask for preprod status, queue PM questions, revise, publish, or run analytics."
                ),
            }
        ]

    for msg in st.session_state[key]:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    prompt = st.chat_input(f"Message agent ({spec_id})…")
    if not prompt:
        return

    st.session_state[key].append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    apply_runtime_to_environ()
    with st.chat_message("assistant"):
        with st.spinner("Thinking…"):
            try:
                # Prefer sidebar-selected spec when message doesn't name another
                reply = agent_reply(prompt, default_spec=spec_id)
            except Exception as exc:  # noqa: BLE001
                reply = f"Error: {exc}"
        st.markdown(reply)
    st.session_state[key].append({"role": "assistant", "content": reply})
