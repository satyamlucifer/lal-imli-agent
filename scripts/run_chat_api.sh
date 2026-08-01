#!/usr/bin/env bash
# Start the OpenAI-compatible chat API for LibreChat (port 8088).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
if [[ -f .env ]]; then
  set -a
  # shellcheck disable=SC1091
  source .env
  set +a
fi
if [[ -f out/.llm_runtime.env ]]; then
  set -a
  # shellcheck disable=SC1091
  source out/.llm_runtime.env
  set +a
fi
export PYTHONPATH="${ROOT}/src:${PYTHONPATH:-}"
if [[ -x .venv/bin/uvicorn ]]; then
  exec .venv/bin/uvicorn lal_imli.chat.openai_server:app --host 0.0.0.0 --port "${CHAT_API_PORT:-8088}"
fi
if command -v uv >/dev/null 2>&1; then
  exec uv run uvicorn lal_imli.chat.openai_server:app --host 0.0.0.0 --port "${CHAT_API_PORT:-8088}"
fi
exec python3 -m uvicorn lal_imli.chat.openai_server:app --host 0.0.0.0 --port "${CHAT_API_PORT:-8088}"
