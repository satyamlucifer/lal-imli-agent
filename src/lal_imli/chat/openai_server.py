"""OpenAI-compatible chat API (optional external clients). Same agent as Streamlit Chat tab."""

from __future__ import annotations

import os
import time
import uuid
from typing import Any

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from lal_imli.chat.agent import agent_reply
from lal_imli.ui.components.llm_settings import apply_runtime_to_environ, load_runtime_env

app = FastAPI(title="lal-imli agent chat", version="0.3.0")


class ChatMessage(BaseModel):
    role: str
    content: str | None = ""


class ChatCompletionRequest(BaseModel):
    model: str = "lal-imli-analytics"
    messages: list[ChatMessage] = Field(default_factory=list)
    stream: bool = False
    temperature: float | None = None


def _expected_chat_key() -> str:
    apply_runtime_to_environ()
    return (os.environ.get("CHAT_API_KEY") or load_runtime_env().get("CHAT_API_KEY") or "").strip()


def _check_auth(authorization: str | None) -> None:
    expected = _expected_chat_key()
    if not expected:
        return
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Missing bearer token")
    token = authorization.split(" ", 1)[1].strip()
    if token != expected:
        raise HTTPException(status_code=401, detail="Invalid bearer token")


def _last_user_text(messages: list[ChatMessage]) -> str:
    for m in reversed(messages):
        if m.role == "user" and (m.content or "").strip():
            return m.content or ""
    return ""


def _completion_response(content: str, model: str) -> dict[str, Any]:
    return {
        "id": f"chatcmpl-{uuid.uuid4().hex[:24]}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": model,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": content},
                "finish_reason": "stop",
            }
        ],
        "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
    }


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/v1/models")
def list_models(authorization: str | None = Header(default=None)) -> dict[str, Any]:
    _check_auth(authorization)
    return {
        "object": "list",
        "data": [
            {"id": "lal-imli-analytics", "object": "model", "owned_by": "lal-imli"},
        ],
    }


@app.post("/v1/chat/completions")
def chat_completions(
    body: ChatCompletionRequest,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    _check_auth(authorization)
    if body.stream:
        raise HTTPException(status_code=400, detail="stream=true not supported")
    user_text = _last_user_text(body.messages)
    if not user_text:
        raise HTTPException(status_code=400, detail="No user message provided")
    content = agent_reply(user_text)
    return _completion_response(content, body.model or "lal-imli-analytics")


def main() -> None:
    import uvicorn

    host = os.environ.get("CHAT_API_HOST", "0.0.0.0")
    port = int(os.environ.get("CHAT_API_PORT", "8088"))
    uvicorn.run("lal_imli.chat.openai_server:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    main()
