#!/usr/bin/env bash
# Run the pair_trading crew.
#
# Usage:
#   ./run.sh                          # mode from .env (default hierarchical), bundled CSV
#   ./run.sh sequential               # force sequential fallback mode
#   ./run.sh hierarchical data/my.csv # explicit mode + custom CSV
#
# Unlike `crewai run` (which loads .env with override=True and clobbers shell
# vars), this script sources .env first and then applies the CLI mode on top.
set -euo pipefail
cd "$(dirname "$0")"

MODE="${1:-}"
CSV="${2:-}"

if [[ ! -f .env ]]; then
  echo "Missing .env — run: cp .env.example .env  and fill in your API key" >&2
  exit 1
fi

set -a
source .env
set +a

if [[ -n "$MODE" ]]; then
  if [[ "$MODE" != "hierarchical" && "$MODE" != "sequential" ]]; then
    echo "Invalid mode '$MODE' — use hierarchical or sequential" >&2
    exit 1
  fi
  export CREW_PROCESS="$MODE"
fi

echo ">> process=${CREW_PROCESS:-hierarchical} csv=${CSV:-data/sample_pair.csv (bundled)}" >&2
uv run run_crew ${CSV:+"$CSV"}
echo ">> done — see output/signal.json and output/run_log.md" >&2
