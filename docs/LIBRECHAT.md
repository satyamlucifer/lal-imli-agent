# Agent chat in Streamlit (+ optional LibreChat)

## Primary surface

| Surface | Job |
|---------|-----|
| **Streamlit** (`make ui`, :8501) | **Everything** — Upload, Publish/Gate, Insights, and **Agent chat** (same tools as LibreChat) |
| **Chat API** (:8088) | Optional OpenAI-compatible bridge for external UIs |
| **LibreChat** (:3080) | Optional Docker UI hitting the chat API |
| **MCP** (`make mcp`) | Same tools over stdio |

Prefer **Agent chat** inside `make ui`. See **[PRODUCT_FLOW.md](PRODUCT_FLOW.md)**.

## Optional LibreChat stack

```bash
make ui
./scripts/run_chat_api.sh
export LAL_IMLI_CHAT_KEY=local-dev-key
./scripts/run_librechat.sh
```

- Ops / chat UI: http://localhost:8501  
- LibreChat: http://localhost:3080  
- Chat API health: http://localhost:8088/healthz  

In LibreChat, select endpoint **lal-imli** / model `lal-imli-analytics`.

Example prompts (work in Streamlit **Agent chat** or LibreChat):

- `analyze 01_express_checkout`
- `Why is iOS OTP lagging on 01_express_checkout?`
- `add question for 01_express_checkout: …`
- `publish 01_express_checkout`

## Notes

- Agent logic lives in `lal_imli.chat.agent` (shared by Streamlit + API).
- Makefile is frozen; use `scripts/run_*.sh` for the optional chat API / LibreChat.
