"""LLM provider router with error-based failover.

Default order for this project: groq → gemini → anthropic (openai optional).
Reads keys/models from os.environ ∪ out/.llm_runtime.env.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

import httpx

from lal_imli.ui.components.llm_settings import apply_runtime_to_environ, load_runtime_env


class AllProvidersFailed(RuntimeError):
    """Raised when every configured provider failed."""


@dataclass
class LLMConfig:
    anthropic_api_key: str = ""
    groq_api_key: str = ""
    openai_api_key: str = ""
    gemini_api_key: str = ""
    anthropic_model: str = "claude-sonnet-4-20250514"
    groq_model: str = "llama-3.3-70b-versatile"
    openai_model: str = "gpt-4o-mini"
    gemini_model: str = "gemini-2.0-flash"
    provider_order: tuple[str, ...] = ("groq", "gemini", "anthropic")


def load_llm_config() -> LLMConfig:
    apply_runtime_to_environ()
    runtime = load_runtime_env()

    def _get(key: str, default: str = "") -> str:
        return (os.environ.get(key) or runtime.get(key) or default).strip()

    order_raw = _get("LLM_PROVIDER_ORDER", "groq,gemini,anthropic")
    order = tuple(p.strip().lower() for p in order_raw.split(",") if p.strip())
    return LLMConfig(
        anthropic_api_key=_get("ANTHROPIC_API_KEY"),
        groq_api_key=_get("GROQ_API_KEY"),
        openai_api_key=_get("OPENAI_API_KEY"),
        gemini_api_key=_get("GEMINI_API_KEY") or _get("GOOGLE_API_KEY"),
        anthropic_model=_get("ANTHROPIC_MODEL_REASONING", "claude-sonnet-4-20250514"),
        groq_model=_get("GROQ_PRIMARY_MODEL", "llama-3.3-70b-versatile"),
        openai_model=_get("OPENAI_MODEL", "gpt-4o-mini"),
        gemini_model=_get("GEMINI_MODEL", "gemini-2.0-flash"),
        provider_order=order or ("groq", "gemini", "anthropic"),
    )


def has_any_provider(cfg: LLMConfig | None = None) -> bool:
    cfg = cfg or load_llm_config()
    return bool(cfg.groq_api_key or cfg.gemini_api_key or cfg.anthropic_api_key or cfg.openai_api_key)


def _is_failover_error(exc: BaseException) -> bool:
    text = str(exc).lower()
    markers = (
        "401",
        "403",
        "429",
        "500",
        "502",
        "503",
        "auth",
        "unauthorized",
        "forbidden",
        "rate",
        "timeout",
        "timed out",
        "connection",
        "api key",
        "api_key",
        "not set",
        "invalid",
        "empty",
        "placeholder",
    )
    return any(m in text for m in markers) or isinstance(exc, (httpx.HTTPError, TimeoutError, ConnectionError))


def _messages_to_anthropic(messages: list[dict[str, str]]) -> tuple[str | None, list[dict[str, Any]]]:
    system = None
    out: list[dict[str, Any]] = []
    for m in messages:
        role = m.get("role", "user")
        content = m.get("content", "")
        if role == "system":
            system = (system + "\n" + content) if system else content
        elif role == "assistant":
            out.append({"role": "assistant", "content": content})
        else:
            out.append({"role": "user", "content": content})
    if not out:
        out = [{"role": "user", "content": "Hello"}]
    return system, out


def _looks_like_placeholder(key: str) -> bool:
    k = key.strip().lower()
    return (not k) or k.endswith("...") or "your-" in k or k in {"sk-...", "gsk_...", "sk-ant-..."}


def _complete_anthropic(cfg: LLMConfig, messages: list[dict[str, str]]) -> str:
    if _looks_like_placeholder(cfg.anthropic_api_key):
        raise RuntimeError("ANTHROPIC_API_KEY not set")
    import anthropic

    system, converted = _messages_to_anthropic(messages)
    client = anthropic.Anthropic(api_key=cfg.anthropic_api_key)
    kwargs: dict[str, Any] = {
        "model": cfg.anthropic_model,
        "max_tokens": 4096,
        "messages": converted,
    }
    if system:
        kwargs["system"] = system
    msg = client.messages.create(**kwargs)
    parts = [b.text for b in msg.content if getattr(b, "type", None) == "text"]
    return "\n".join(parts).strip() or "(empty anthropic response)"


def _complete_openai_compat(
    *,
    base_url: str,
    api_key: str,
    model: str,
    messages: list[dict[str, str]],
    timeout: float = 60.0,
) -> str:
    if _looks_like_placeholder(api_key):
        raise RuntimeError("API key not set for OpenAI-compat provider")
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    payload = {"model": model, "messages": messages, "temperature": 0.2}
    with httpx.Client(timeout=timeout) as client:
        r = client.post(f"{base_url.rstrip('/')}/chat/completions", headers=headers, json=payload)
        if r.status_code >= 400:
            raise RuntimeError(f"HTTP {r.status_code}: {r.text[:500]}")
        data = r.json()
    return str(data["choices"][0]["message"]["content"]).strip()


def complete(messages: list[dict[str, str]], cfg: LLMConfig | None = None) -> str:
    """Try providers in order; failover on auth/rate-limit/5xx/timeout."""
    cfg = cfg or load_llm_config()
    errors: list[str] = []
    for provider in cfg.provider_order:
        try:
            if provider == "anthropic":
                return _complete_anthropic(cfg, messages)
            if provider == "groq":
                return _complete_openai_compat(
                    base_url="https://api.groq.com/openai/v1",
                    api_key=cfg.groq_api_key,
                    model=cfg.groq_model,
                    messages=messages,
                )
            if provider in {"gemini", "google"}:
                return _complete_openai_compat(
                    # Google AI Studio OpenAI-compatible endpoint
                    base_url="https://generativelanguage.googleapis.com/v1beta/openai",
                    api_key=cfg.gemini_api_key,
                    model=cfg.gemini_model,
                    messages=messages,
                )
            if provider == "openai":
                return _complete_openai_compat(
                    base_url="https://api.openai.com/v1",
                    api_key=cfg.openai_api_key,
                    model=cfg.openai_model,
                    messages=messages,
                )
            errors.append(f"{provider}: unknown provider")
        except Exception as exc:  # noqa: BLE001
            if _is_failover_error(exc):
                errors.append(f"{provider}: {exc}")
                continue
            raise
    raise AllProvidersFailed("All LLM providers failed: " + " | ".join(errors))
