Build a CrewAI project called `pair_trading` that ingests historical price data for two
products, X and Y, and outputs a structured buy/sell signal for the pair.

## Project setup
- Scaffold with the standard CrewAI layout: src/pair_trading/config/agents.yaml,
  config/tasks.yaml, crew.py, main.py, and a tools/ package.
- Python 3.13 compatible. Dependencies: crewai[tools], pandas, numpy, statsmodels, pydantic.
- LLM configured via .env (MODEL + API key), no hardcoded keys.
- Input: CLI arg pointing to a CSV with columns [date, price_x, price_y] (bundle a sample
  CSV of a synthetic cointegrated pair generated with numpy). Data is loaded once and
  accessed through tools — never pasted raw into prompts.

## Architecture: 6 agents
All agents share the full toolset (see Tools section) — the difference between them is
their role, goal, and task, not their tool access.
1. Scout (researcher): identifies the opportunity. Computes correlation, OLS hedge ratio,
   ADF cointegration p-value, spread half-life, and current z-score via the tools.
   Output: an opportunity brief stating whether the pair is tradeable and why.
2. Maestro (supervisor): manager agent. Delegates analysis to the three strategy analysts
   and passes their reports to Verdict. Maestro performs no analysis itself.
3. Sigma (subworker 1): analyzes Strategy 1 — z-score mean reversion. Rolling spread
   mean/std (default 30 bars), enter at |z| >= 2, exit at z ~ 0, stop at |z| >= 3.
4. Anchor (subworker 2): analyzes Strategy 2 — cointegration hedge-ratio trading. Trade
   the OLS residual spread with the same z-score entry/exit logic on the residual.
5. Drift (subworker 3): analyzes Strategy 3 — momentum/ratio breakout. Trade X/Y ratio
   breakouts (20-bar Donchian channel) to cover regimes where mean reversion fails.
6. Verdict (evaluator): compares the three strategy reports net of costs (default 10 bps
   per leg, parameterized), selects the best or outputs HOLD, and emits the final signal.

## Process
- Preferred: Process.hierarchical with manager_agent=Maestro, allow_delegation=True.
- Fallback (implement this if hierarchical delegation misbehaves): Process.sequential
  where the three analyst tasks run with async_execution=True in parallel, and the
  evaluation task lists all prior tasks as context. Keep Maestro as a coordinator agent
  that synthesizes the brief handoff in this mode.

## Tools: shared by all agents; tools compute, agents interpret
No LLM ever calculates statistics. Implement three custom tools:
- PairDataTool: loads/caches the CSV, returns row count, date range, and tail summary.
- PairStatsTool: correlation, hedge ratio, ADF p-value, half-life, rolling z-score.
- StrategyBacktestTool(strategy_name, params): vectorized pandas backtest for the three
  strategies including fees/slippage; returns JSON with net_return, win_rate,
  max_drawdown, num_trades, and current_signal_state.
Tool access rules:
- Attach all three tools to Scout, Sigma, Anchor, Drift, and Verdict.
- Exception: in hierarchical mode, Maestro (the manager_agent) must have NO tools —
  CrewAI raises a validation error if the manager agent carries tools. In the sequential
  fallback, Maestro may hold the tools too, but should still delegate rather than compute.
- Enable tool result caching (cache=True / cache_function keyed on tool inputs) so
  repeated identical calls across agents return the same cached result instead of
  recomputing — keeps agents consistent and cuts cost.
Agents receive tool JSON and write interpretation only.

## Output schema
Verdict's task uses output_pydantic:

class PairSignal(BaseModel):
    pair: str
    timestamp: str
    signal: Literal["LONG_X_SHORT_Y", "SHORT_X_LONG_Y", "HOLD", "EXIT"]
    chosen_strategy: str
    hedge_ratio: float
    entry_zscore: float
    stop_zscore: float
    confidence: float  # 0 to 1
    rationale: str
    strategy_scores: dict

main.py prints this JSON and writes it to output/signal.json.

## Guardrails
- Signal generation only — no exchange keys, no order placement code anywhere.
- If Scout finds ADF p-value > 0.10 or correlation < 0.5, the pair is flagged unsuitable
  and Verdict must output HOLD with that rationale.
- Log every tool call's inputs/outputs to output/run_log.md for auditability.

## Acceptance criteria
- `crewai run` with the bundled sample CSV completes end-to-end and produces valid
  PairSignal JSON.
- Unit tests (pytest) for the three backtest functions against the synthetic cointegrated
  series, asserting each produces sensible entry/exit signals.
- README covering uv setup, .env config, and an example run command.