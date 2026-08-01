"""OWNER D — LLM API keys / models persisted to out/.llm_runtime.env for agents + chat."""

from __future__ import annotations

import os
from pathlib import Path

RUNTIME_ENV_PATH = Path("out") / ".llm_runtime.env"

_KEYS = (
    "ANTHROPIC_API_KEY",
    "GROQ_API_KEY",
    "GEMINI_API_KEY",
    "GOOGLE_API_KEY",
    "OPENAI_API_KEY",
    "ANTHROPIC_MODEL_REASONING",
    "ANTHROPIC_MODEL_FAST",
    "GROQ_PRIMARY_MODEL",
    "GROQ_FALLBACK_MODELS",
    "GEMINI_MODEL",
    "OPENAI_MODEL",
    "LLM_PROVIDER_ORDER",
    "CHAT_API_KEY",
    "LIBRECHAT_URL",
)


def runtime_env_path() -> Path:
    return RUNTIME_ENV_PATH


def load_runtime_env(path: Path | None = None) -> dict[str, str]:
    """Parse KEY=value lines from the runtime env file."""
    p = path or RUNTIME_ENV_PATH
    out: dict[str, str] = {}
    if not p.exists():
        return out
    for line in p.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key:
            out[key] = val
    return out


def save_runtime_env(values: dict[str, str], path: Path | None = None) -> Path:
    """Write non-empty KEY=value pairs (keeps unknown keys from previous file)."""
    p = path or RUNTIME_ENV_PATH
    p.parent.mkdir(parents=True, exist_ok=True)
    existing = load_runtime_env(p)
    merged = {**existing}
    for k, v in values.items():
        if v is None:
            continue
        v = str(v).strip()
        if v:
            merged[k] = v
        elif k in merged:
            del merged[k]
    lines = [f"{k}={merged[k]}" for k in sorted(merged)]
    p.write_text("\n".join(lines) + ("\n" if lines else ""))
    return p


def merged_environ(extra: dict[str, str] | None = None) -> dict[str, str]:
    """os.environ ∪ runtime file ∪ optional extras (extras win)."""
    env = dict(os.environ)
    env.update(load_runtime_env())
    if extra:
        env.update({k: v for k, v in extra.items() if v})
    return env


def apply_runtime_to_environ() -> dict[str, str]:
    """Load runtime file into os.environ (process-local). Returns applied keys."""
    loaded = load_runtime_env()
    for k, v in loaded.items():
        os.environ[k] = v
    return loaded


def render_sidebar() -> dict[str, str]:
    """Streamlit sidebar form for LLM keys/models. Returns saved values."""
    import streamlit as st

    current = load_runtime_env()
    st.sidebar.markdown("### LLM providers")
    st.sidebar.caption("Saved to `out/.llm_runtime.env` (not committed). Used by Run + chat API.")

    anthropic_key = st.sidebar.text_input(
        "Anthropic API key (optional later)",
        value=current.get("ANTHROPIC_API_KEY", ""),
        type="password",
        key="llm_anthropic_key",
    )
    groq_key = st.sidebar.text_input(
        "Groq API key",
        value=current.get("GROQ_API_KEY", ""),
        type="password",
        key="llm_groq_key",
    )
    gemini_key = st.sidebar.text_input(
        "Gemini API key (Google AI Studio)",
        value=current.get("GEMINI_API_KEY", "") or current.get("GOOGLE_API_KEY", ""),
        type="password",
        key="llm_gemini_key",
    )
    openai_key = st.sidebar.text_input(
        "OpenAI API key (optional)",
        value=current.get("OPENAI_API_KEY", ""),
        type="password",
        key="llm_openai_key",
    )
    reasoning = st.sidebar.text_input(
        "Anthropic reasoning model",
        value=current.get("ANTHROPIC_MODEL_REASONING", "claude-sonnet-4-20250514"),
        key="llm_reasoning",
    )
    fast = st.sidebar.text_input(
        "Anthropic fast model",
        value=current.get("ANTHROPIC_MODEL_FAST", "claude-haiku-4-20250514"),
        key="llm_fast",
    )
    groq_model = st.sidebar.text_input(
        "Groq primary model",
        value=current.get("GROQ_PRIMARY_MODEL", "llama-3.3-70b-versatile"),
        key="llm_groq_model",
    )
    gemini_model = st.sidebar.text_input(
        "Gemini model",
        value=current.get("GEMINI_MODEL", "gemini-2.0-flash"),
        key="llm_gemini_model",
    )
    openai_model = st.sidebar.text_input(
        "OpenAI model",
        value=current.get("OPENAI_MODEL", "gpt-4o-mini"),
        key="llm_openai_model",
    )
    order = st.sidebar.text_input(
        "Provider failover order",
        value=current.get("LLM_PROVIDER_ORDER", "groq,gemini,anthropic"),
        key="llm_order",
        help="Comma-separated: groq, gemini, anthropic, openai",
    )
    chat_key = st.sidebar.text_input(
        "Chat API bearer (LibreChat)",
        value=current.get("CHAT_API_KEY", ""),
        type="password",
        key="llm_chat_api_key",
    )
    libre_url = st.sidebar.text_input(
        "LibreChat URL",
        value=current.get("LIBRECHAT_URL", "http://localhost:3080"),
        key="llm_librechat_url",
    )

    values = {
        "ANTHROPIC_API_KEY": anthropic_key,
        "GROQ_API_KEY": groq_key,
        "GEMINI_API_KEY": gemini_key,
        "OPENAI_API_KEY": openai_key,
        "ANTHROPIC_MODEL_REASONING": reasoning,
        "ANTHROPIC_MODEL_FAST": fast,
        "GROQ_PRIMARY_MODEL": groq_model,
        "GEMINI_MODEL": gemini_model,
        "OPENAI_MODEL": openai_model,
        "LLM_PROVIDER_ORDER": order,
        "CHAT_API_KEY": chat_key,
        "LIBRECHAT_URL": libre_url,
    }

    if st.sidebar.button("Save LLM settings", type="primary"):
        path = save_runtime_env(values)
        apply_runtime_to_environ()
        st.sidebar.success(f"Saved → {path}")

    st.sidebar.caption("Prefer **Agent chat** tab in this UI. Optional Docker LibreChat uses the same API.")
    st.sidebar.markdown(f"[Optional LibreChat]({libre_url or 'http://localhost:3080'})")
    return values
