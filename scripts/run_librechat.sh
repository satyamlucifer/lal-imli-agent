#!/usr/bin/env bash
# Start LibreChat via docker compose (UI on http://localhost:3080).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT/librechat"
docker compose up -d
echo "LibreChat: http://localhost:3080"
echo "Point custom endpoint at http://host.docker.internal:8088/v1 (run ./scripts/run_chat_api.sh first)."
