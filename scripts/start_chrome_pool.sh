#!/usr/bin/env bash
# Start 7 isolated Google Chrome instances for 3-track parallel real-estate collection:
#   - Ports 9321..9324 (chrome-1..chrome-4): Npay 부동산 4-way parallel
#   - Ports 9325..9327 (chrome-5..chrome-7): Court auction 3-court parallel
# Uses separate user-data-dir profiles so personal Chrome is untouched and no Allow popup appears.

set -euo pipefail

POOL_DIR="${HOME}/.chrome-estate-pool"
WORKERS="${1:-7}"
BASE_PORT=9321

mkdir -p "$POOL_DIR"

echo "Starting ${WORKERS} dedicated Chrome worker(s) (ports ${BASE_PORT}..$((BASE_PORT + WORKERS - 1)))..."
for i in $(seq 1 "$WORKERS"); do
  PORT=$((BASE_PORT + i - 1))
  PROFILE_DIR="${POOL_DIR}/worker-${i}"
  mkdir -p "$PROFILE_DIR"

  if curl -sf "http://127.0.0.1:${PORT}/json/version" >/dev/null 2>&1; then
    echo "  [worker-${i}] Port ${PORT} already running — reusing."
    continue
  fi

  open -na "Google Chrome" --args \
    --remote-debugging-port="${PORT}" \
    --user-data-dir="${PROFILE_DIR}" \
    --no-first-run \
    --no-default-browser-check \
    --disable-background-timer-throttling \
    --window-size=1280,900 \
    "about:blank"

  echo "  [worker-${i}] Launched on http://127.0.0.1:${PORT}"
  sleep 0.4
done

echo "Waiting for DevTools endpoints..."
failed=0
for i in $(seq 1 "$WORKERS"); do
  PORT=$((BASE_PORT + i - 1))
  ready=0
  for _ in $(seq 1 30); do
    if curl -sf "http://127.0.0.1:${PORT}/json/version" >/dev/null 2>&1; then
      echo "  [OK] http://127.0.0.1:${PORT} ready"
      ready=1
      break
    fi
    sleep 0.5
  done
  if [[ "$ready" -ne 1 ]]; then
    echo "  [ERROR] http://127.0.0.1:${PORT} did not respond in time." >&2
    failed=1
  fi
done

if [[ "$failed" -ne 0 ]]; then
  exit 1
fi

echo "Chrome pool ready (${WORKERS} workers). Run ./scripts/stop_chrome_pool.sh when finished."
