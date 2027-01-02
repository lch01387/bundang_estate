#!/usr/bin/env bash
# Register 7 chrome-devtools-mcp servers (chrome-1 .. chrome-7) in Antigravity CLI,
# bound to the dedicated Chrome pool ports (9321..9327):
#   - chrome-1..chrome-4 (9321..9324): Npay 부동산 4-way parallel collection
#   - chrome-5..chrome-7 (9325..9327): Court auction 3-court parallel collection

set -euo pipefail

WORKERS="${1:-7}"
START_IDX="${2:-1}"
BASE_PORT=9321

if ! command -v agy >/dev/null 2>&1; then
  echo "[ERROR] 'agy' CLI not found in PATH." >&2
  exit 1
fi

for i in $(seq "$START_IDX" "$WORKERS"); do
  PORT=$((BASE_PORT + i - 1))
  NAME="chrome-${i}"
  echo "Registering MCP server '${NAME}' -> http://127.0.0.1:${PORT}"
  agy mcp add "${NAME}" -- npx -y chrome-devtools-mcp@latest "--browser-url=http://127.0.0.1:${PORT}"
done

echo "Done. Restart or start a new 'agy' session so the agent discovers chrome-${START_IDX}..chrome-${WORKERS} MCP tools."
