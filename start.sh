#!/usr/bin/env bash
set -euo pipefail
if [ ! -f .env ]; then cp .env.example .env; echo "Created .env. Add OPENAI_API_KEY to enable Genie chat."; fi
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 &
API_PID=$!
MCP_PORT=8001 python -m app.mcp_server &
MCP_PID=$!
trap 'kill "$API_PID" "$MCP_PID" 2>/dev/null || true' EXIT INT TERM
wait
