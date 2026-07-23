# pair_trading

A CrewAI multi-agent crew that analyzes a two-asset price series and emits a
structured pair-trading signal. Six agents collaborate; **all statistics are
computed by tools** (pandas / numpy / statsmodels) — the LLM agents only
interpret tool JSON, never calculate.

| Agent   | Role                                                                  |
|---------|-----------------------------------------------------------------------|
| Scout   | Researcher — correlation, hedge ratio, ADF p-value, half-life, z-score |
| Maestro | Supervisor — coordinates, delegates, performs no analysis, has no tools |
| Sigma   | Strategy 1 — z-score mean reversion on the naive spread `x − y`        |
| Anchor  | Strategy 2 — mean reversion on the OLS residual `x − β·y`              |
| Drift   | Strategy 3 — 20-bar Donchian breakout on the ratio `x / y`             |
| Verdict | Evaluator — compares strategies net of fees, emits the final signal    |

Output is a `PairSignal` JSON (signal ∈ `LONG_X_SHORT_Y | SHORT_X_LONG_Y |
HOLD | EXIT`, plus chosen strategy, hedge ratio, confidence, rationale, and
per-strategy scores), printed and written to `output/signal.json`.

## Setup

Requires Python 3.10–3.13 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
cp .env.example .env   # then edit .env
```

`.env` needs at minimum:

```bash
MODEL=anthropic/claude-sonnet-5
ANTHROPIC_API_KEY=sk-ant-...
```

Any litellm-supported provider works (e.g. `MODEL=openai/gpt-4o` with
`OPENAI_API_KEY`).

## Running

See [run.md](run.md) for full instructions. Quick version:

```bash
make setup                 # uv sync + create .env (then add your API key)
make run                   # mode from .env, bundled sample CSV
make run-seq CSV=data/fcpo_pbes_pair.csv
```

or via the shell script:

```bash
./run.sh                   # mode from .env, bundled data/sample_pair.csv
./run.sh sequential        # force the sequential fallback mode
./run.sh hierarchical data/my.csv
```

or directly:

```bash
crewai run                 # uses the bundled data/sample_pair.csv
```

With a custom CSV (columns `date, price_x, price_y`):

```bash
uv run run_crew path/to/your.csv
```

or set `PAIR_CSV=path/to/your.csv` in `.env`. Note: `crewai run` loads `.env`
with `override=True`, so a value in `.env` beats a shell-exported variable.

### Process modes

- `CREW_PROCESS=hierarchical` (default): `Process.hierarchical` with Maestro
  as `manager_agent` (no tools, per CrewAI's manager rules).
- `CREW_PROCESS=sequential`: fallback if hierarchical delegation misbehaves.
  The three analyst tasks run in parallel (`async_execution=True`) and
  Maestro becomes a coordinator agent that writes the Scout→analyst handoff.

Other knobs: `FEE_BPS` (fee per leg per side, default 10) and `CAPITAL`
(amount for the signal's capital-projection block, default 100000).

## Outputs

- `output/signal.json` — the final `PairSignal`.
- `output/run_log.md` — audit trail of every tool call's inputs and outputs.

## Sample data

`data/sample_pair.csv` is a seeded synthetic cointegrated pair (500 business
days): `price_y` is a random walk, `price_x = 10 + 1.5·price_y + OU noise`
with a ~4.6-bar half-life. Regenerate with:

```bash
uv run python scripts/generate_sample_data.py
```

## Tests

```bash
uv run pytest
```

Tests cover the pure analytics and backtest modules only — no LLM calls:
hedge-ratio/ADF/half-life recovery on the synthetic pair, entry/exit/stop
invariants, fee accounting (including the 4-leg cost of a position flip),
Donchian no-lookahead, and edge cases.

## Web console (UI)

A FastAPI backend + React single-page app for uploading data, launching runs,
watching the crew execute live, and reviewing/auditing signals. It wraps the
same crew as `run.sh` (via `ui/runner.py`, which shells out to
`uv run run_crew`) and does **not** modify `run.sh` or the crew.

```bash
./ui.sh            # serve on http://127.0.0.1:8000
./ui.sh 9000       # custom port
```

Screens: **Run Setup** (CSV upload/drag-drop or bundled sample, validation,
price/spread/z-score preview, parameters) → **Pipeline Monitor** (live DAG,
per-agent state, streaming tool-call audit feed, cancel) → **Run Results**
(Opportunity Brief, Strategy Comparison, Signal Detail with raw JSON download)
→ **Run History & Audit** (reproducible runs table, filters, re-run, searchable
audit log). Each run is snapshotted under `output/runs/<run_id>/`
(input CSV, params, signal.json, run_log.md) for reproducibility.

Wired parameters are `CREW_PROCESS` (process mode) and `FEE_BPS` (fees); the
strategy-spec parameters (window 30, entry |z| 2, exit z 0, stop |z| 3, Donchian
20) are fixed in the crew's tools and shown read-only. Requires `.env` (same as
the CLI); UI deps (`fastapi`, `uvicorn`, `python-multipart`) are pulled on the
fly by `uv run --with`, so nothing is added to the crew's runtime dependencies.

## Guardrails & limitations

- **Signal generation only.** There is no exchange connectivity and no order
  placement code anywhere in this project.
- If ADF p-value > 0.10 or correlation < 0.5, the pair is flagged unsuitable
  and the final signal is forced to HOLD — both in Verdict's instructions and
  by a programmatic post-check in `main.py` that overrides the LLM.
- The OLS hedge ratio is estimated on the full sample (in-sample); Donchian
  bands use the prior bar's channel to avoid lookahead. This is a teaching
  scaffold, not investment advice.

## Troubleshooting

- **Hierarchical mode loops or skips analysts** → run with
  `CREW_PROCESS=sequential`.
- **HTTP 429 / rate limits** (three analysts run concurrently in sequential
  mode) → add `max_rpm` to the agents in `src/pair_trading/crew.py`.
- **`Manager agent should not have tools`** → Maestro must keep `tools=[]`
  in hierarchical mode; don't attach the toolset to it.
