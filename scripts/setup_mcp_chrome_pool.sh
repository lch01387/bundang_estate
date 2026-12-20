#!/usr/bin/env bash
# Register 4 chrome-devtools-mcp servers (chrome-1 .. chrome-4) in Antigravity CLI,
# bound to the 4 dedicated Chrome pool ports (9321..9324).

set -euo pipefail

WORKERS="${1:-4}"
BASE_PORT=9321

if ! command -v agy >/dev/null 2>&1; then
  echo "[ERROR] 'agy' CLI not found in PATH." >&2
  exit 1
fi

for i in $(seq 1 "$WORKERS"); do
  PORT=$((BASE_PORT + i - 1))
  NAME="chrome-${i}"
  echo "Registering MCP server '${NAME}' -> http://127.0.0.1:${PORT}"
  agy mcp add "${NAME}" -- npx -y chrome-devtools-mcp@latest "--browser-url=http://127.0.0.1:${PORT}"
done

echo "Done. Restart or start a new 'agy' session so the agent discovers chrome-1..chrome-${WORKERS} MCP tools."
