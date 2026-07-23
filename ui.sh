#!/usr/bin/env bash
# Launch the Pair Trading Console (FastAPI backend + React SPA).
#
#   ./ui.sh              # serve on http://127.0.0.1:8000
#   ./ui.sh 9000         # custom port
#
# This wraps the same crew as run.sh (via ui/runner.py -> `uv run run_crew`);
# it does not modify run.sh or the crew. Signals only — no orders are placed.
set -euo pipefail
cd "$(dirname "$0")"

PORT="${1:-8000}"

if [[ ! -f .env ]]; then
  echo "Missing .env — run: cp .env.example .env  and fill in your API key" >&2
  exit 1
fi

echo ">> Pair Trading Console at http://127.0.0.1:${PORT}" >&2
exec uv run --with fastapi --with 'uvicorn[standard]' --with python-multipart \
  uvicorn ui.server:app --host 127.0.0.1 --port "$PORT"
