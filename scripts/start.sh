#!/bin/bash
# Read new mail once. Run it by hand or every few minutes (see docs/install.md). Sends nothing.
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$PATH:$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin"  # cron has a short PATH
[ -f .env ] || { echo "No .env file: run scripts/setup.sh first."; exit 1; }

mkdir -p logs
# one run at a time: a second one would process the same mail twice
mkdir logs/lock 2>/dev/null || { echo "A run is already in progress (or delete logs/lock)."; exit 0; }
trap 'rmdir logs/lock' EXIT

{
  date
  docker compose up -d --wait db
  uv run --env-file .env python -m tqa fetch
  uv run --env-file .env python -m tqa report
} 2>&1 | tee -a logs/fetch.log
