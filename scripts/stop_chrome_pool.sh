#!/usr/bin/env bash
# Stop ONLY the dedicated Chrome pool instances started by start_chrome_pool.sh.
# Never touches your personal Chrome browser.

set -euo pipefail

POOL_DIR="${HOME}/.chrome-estate-pool"

if pgrep -f "user-data-dir=${POOL_DIR}/worker-" >/dev/null 2>&1; then
  pkill -f "user-data-dir=${POOL_DIR}/worker-" 2>/dev/null || true
  sleep 1
  echo "Dedicated Chrome pool stopped."
else
  echo "No dedicated Chrome pool instances running."
fi
