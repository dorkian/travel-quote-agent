#!/bin/bash
# One-time setup on macOS or Linux. Safe to run again: it never overwrites .env.
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$PATH:$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin"

for tool in docker ollama uv; do
  command -v "$tool" >/dev/null || { echo "Please install $tool first (see docs/install.md)."; exit 1; }
done
docker info >/dev/null 2>&1 || { echo "Start Docker Desktop, then run this again."; exit 1; }
ollama list >/dev/null 2>&1 || { echo "Start Ollama, then run this again."; exit 1; }

ollama pull qwen2.5:7b
ollama pull nomic-embed-text
uv sync
docker compose up -d --wait db
uv run python -m tqa ingest

if [ ! -f .env ]; then
  cp .env.example .env
  echo "Now open .env and fill in TQA_IMAP_USER and TQA_IMAP_PASSWORD."
fi
echo "Setup finished. Run scripts/start.sh to read new mail."
