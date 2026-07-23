# Running pair_trading

## 1. One-time setup

```bash
make setup          # uv sync + creates .env from .env.example if missing
```

Then edit `.env` and set your LLM credentials. Current setup uses the Zhipu
GLM Anthropic-compatible endpoint (see `credentials/glm-url-key.md`):

```bash
MODEL=anthropic/claude-sonnet-4      # label only — the server routes to glm-4.7
ANTHROPIC_API_KEY=<your key>
ANTHROPIC_API_BASE=https://open.bigmodel.cn/api/anthropic
ANTHROPIC_BASE_URL=https://open.bigmodel.cn/api/anthropic
CREW_PROCESS=hierarchical            # or sequential
FEE_BPS=10
```

Any litellm/Anthropic-compatible provider works; for real Anthropic just set
`MODEL=anthropic/claude-sonnet-5` + `ANTHROPIC_API_KEY` and drop the base-URL
lines.

## 2. Run the crew

```bash
make run                             # mode from .env, bundled sample CSV
make run-hier                        # force hierarchical (Maestro as manager)
make run-seq                         # force sequential fallback (analysts in parallel)
make run CSV=data/fcpo_pbes_pair.csv # any pair CSV [date, price_x, price_y]
```

Equivalent without make: `./run.sh [hierarchical|sequential] [path/to.csv]`,
or plain `crewai run` (reads everything from `.env`).

### Capital projection

Every signal includes a `capital_projection` block showing what your capital
would have generated per strategy over the backtest period, and — when the
signal is actionable — a per-leg position plan at the last bar's prices.
Default capital is 100,000; override per run:

```bash
make run CAPITAL=250000
CAPITAL=250000 ./run.sh sequential      # (only if CAPITAL is not set in .env)
```

The projection is computed programmatically (not by the LLM) and is a
historical extrapolation, not a forecast.

## 3. Outputs

| File | Contents |
|------|----------|
| `output/signal.json` | Final `PairSignal` (signal, chosen strategy, confidence, rationale, per-strategy net returns) |
| `output/run_log.md`  | Audit trail of every tool call's inputs and outputs |

Each run overwrites both files — copy them elsewhere if you want to keep a
run (`cp output/signal.json output/signal_myrun.json`).

### PDF report

```bash
make report                          # output/signal.json -> output/signal_report.pdf
```

Renders the latest signal as a one-page PDF (signal banner, key fields,
strategy scores, rationale). To render an archived signal:

```bash
uv run --with fpdf2 python scripts/signal_report.py output/signal_myrun.json output/myrun.pdf
```

## 4. Data utilities

```bash
make data                            # regenerate the synthetic sample CSV
make merge X=data/FCPO_Dec23_1min.csv Y=data/PBES_Dec23_1min.csv \
     OUT=data/fcpo_pbes_pair.csv FREQ=1h
```

`make merge` converts two raw OHLCV CSVs (any files with a timestamp column
and a Close column) into the pair format by resampling to `FREQ` closes and
inner-joining the periods where both instruments traded.

## 5. Tests

```bash
make test                            # 26 pytest tests, pure math only — no LLM calls
```

## Notes & gotchas

- `crewai run` loads `.env` with `override=True`, so values in `.env` beat
  shell-exported variables. `./run.sh` (and the make targets) source `.env`
  first and then apply the CLI mode on top, so the mode argument always wins.
- Guardrail: if ADF p-value (OLS residual) > 0.10 or correlation < 0.5, the
  signal is forced to HOLD — by Verdict's instructions and, as a backstop, by
  a programmatic post-check in `main.py`.
- If hierarchical mode misbehaves (delegation loops, skipped analysts), use
  `make run-seq`.
