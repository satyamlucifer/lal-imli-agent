"""Chat API + LLM router tests (Owner D)."""

from __future__ import annotations

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from lal_imli.chat import llm_router
from lal_imli.chat.llm_router import AllProvidersFailed, LLMConfig, complete
from lal_imli.chat.openai_server import app


@pytest.fixture()
def client():
    return TestClient(app)


def test_models_endpoint(client):
    r = client.get("/v1/models")
    assert r.status_code == 200
    ids = [m["id"] for m in r.json()["data"]]
    assert "lal-imli-analytics" in ids


def test_chat_completions_calls_ask_question(client):
    with patch("lal_imli.chat.openai_server.ask_question", return_value="# Insights\nok") as ask:
        with patch("lal_imli.chat.openai_server.llm_router.load_llm_config") as cfg:
            cfg.return_value = LLMConfig()  # no keys → skip phrasing
            r = client.post(
                "/v1/chat/completions",
                json={
                    "model": "lal-imli-analytics",
                    "messages": [{"role": "user", "content": "Why is OTP low on 01_express_checkout?"}],
                },
            )
    assert r.status_code == 200
    body = r.json()
    assert body["choices"][0]["message"]["content"].startswith("# Insights")
    ask.assert_called_once()
    assert ask.call_args[0][0] == "01_express_checkout"


def test_chat_completions_plan_only(client):
    with patch("lal_imli.chat.openai_server.plan_queries", return_value="# Plan\n- q1") as plan:
        with patch("lal_imli.chat.openai_server.llm_router.load_llm_config") as cfg:
            cfg.return_value = LLMConfig()
            r = client.post(
                "/v1/chat/completions",
                json={
                    "model": "lal-imli-analytics",
                    "messages": [{"role": "user", "content": "show plan for 01_express_checkout"}],
                },
            )
    assert r.status_code == 200
    assert "Plan" in r.json()["choices"][0]["message"]["content"]
    plan.assert_called_once_with("01_express_checkout")


def test_chat_api_key_required_when_set(client, monkeypatch):
    monkeypatch.setenv("CHAT_API_KEY", "secret")
    r = client.get("/v1/models")
    assert r.status_code == 401
    r2 = client.get("/v1/models", headers={"Authorization": "Bearer secret"})
    assert r2.status_code == 200
    monkeypatch.delenv("CHAT_API_KEY", raising=False)


def test_router_fails_over_to_second_provider(monkeypatch):
    cfg = LLMConfig(
        anthropic_api_key="bad",
        groq_api_key="gkey",
        provider_order=("anthropic", "groq"),
        groq_model="llama-test",
    )

    def _anth(*_a, **_k):
        raise RuntimeError("401 unauthorized")

    def _compat(*, base_url, api_key, model, messages, timeout=60.0):
        assert "groq" in base_url
        return "from-groq"

    with patch.object(llm_router, "_complete_anthropic", side_effect=_anth):
        with patch.object(llm_router, "_complete_openai_compat", side_effect=_compat):
            out = complete([{"role": "user", "content": "hi"}], cfg=cfg)
    assert out == "from-groq"


def test_router_groq_then_gemini():
    cfg = LLMConfig(
        groq_api_key="bad",
        gemini_api_key="gkey",
        provider_order=("groq", "gemini"),
        gemini_model="gemini-2.0-flash",
    )

    def _compat(*, base_url, api_key, model, messages, timeout=60.0):
        if "groq" in base_url:
            raise RuntimeError("401 unauthorized")
        assert "generativelanguage" in base_url
        return "from-gemini"

    with patch.object(llm_router, "_complete_openai_compat", side_effect=_compat):
        out = complete([{"role": "user", "content": "hi"}], cfg=cfg)
    assert out == "from-gemini"


def test_router_all_fail():
    cfg = LLMConfig(provider_order=("anthropic",), anthropic_api_key="")
    with pytest.raises(AllProvidersFailed):
        complete([{"role": "user", "content": "hi"}], cfg=cfg)
