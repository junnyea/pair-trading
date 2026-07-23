# PRD — Pair Trading Console (UI/UX)

**Product:** Web console for the `pair_trading` CrewAI workflow
**Version:** v1.0 draft · **Date:** 23 Jul 2026 · **Owner:** Head of AI Solutions
**Status:** Proposed

---

## 1. Problem statement

The pair trading crew (Scout → Maestro → Sigma / Anchor / Drift → Verdict) currently runs as a CLI process that emits a JSON file. The operator has no visibility into what the agents are doing while a run executes, no easy way to compare the three strategy analyses, and no interface to review, trust, or audit a signal before acting on it. Without a UI, every run requires reading raw logs and JSON by hand, which slows iteration, hides failures (e.g., one analyst silently underperforming), and makes it impossible for anyone other than the builder to use the system.

## 2. Goals

1. **Time to signal:** an operator can go from raw XY data to a reviewed signal in under 5 minutes, including run time.
2. **Run transparency:** at any moment during a run, the operator can see which agent is active, what tool it last called, and its streaming output — identify a stalled or failed agent within 10 seconds of looking at the screen.
3. **Decision confidence:** 100% of emitted signals (including HOLD) are displayed with rationale, chosen strategy, and the comparison data that produced them — no unexplained outputs.
4. **Auditability:** every historical run is reproducible from the UI — same data, same parameters, one click.
5. **Safe framing:** the UI makes it structurally impossible to mistake this for an execution platform — signals only, clearly labeled.

## 3. Non-goals

- **Live order execution / brokerage integration.** The system generates signals only. Execution is a separate, later initiative with its own risk controls. No exchange keys anywhere in this product.
- **Real-time streaming market data.** v1 operates on uploaded CSVs or on-demand ticker pulls, not tick-by-tick feeds. Streaming changes the architecture materially and isn't needed to validate the workflow.
- **Strategy authoring in the UI.** Editing strategy code or adding a fourth analyst happens in the repo, not the console. The UI parameterizes existing strategies only.
- **Multi-tenant auth, roles, and team workspaces.** v1 is a single-operator internal tool. Basic access protection only.
- **Mobile-first design.** Desktop-first; charts, logs, and comparison tables need width. Mobile is read-only at best (P2).

## 4. Users

- **Operator (primary):** the quant/builder. Configures data and parameters, launches runs, inspects agent behavior, consumes signals, debugs failures. Technical; comfortable with z-scores and JSON.
- **Reviewer (secondary):** a colleague or risk observer. Reads completed runs, checks rationale and guardrails, does not launch runs. Needs clarity without CrewAI knowledge.

## 5. User stories

**Operator**
- As an operator, I want to upload a CSV (or enter two tickers and a lookback) and see the data validated and previewed before running, so that I don't waste a run on malformed data.
- As an operator, I want to watch the agent pipeline execute live with per-agent status and logs, so that I can spot stalls, tool errors, or runaway delegation immediately.
- As an operator, I want Scout's opportunity brief presented as a verdict (tradeable / unsuitable) with the supporting statistics, so that I can sanity-check the premise before reading strategies.
- As an operator, I want the three strategy analyses side by side with identical metrics, so that I can see why Verdict picked one over the others.
- As an operator, I want the final signal with hedge ratio, entry/stop z-scores, confidence, and rationale in one view, plus the raw JSON, so that I can act on it or pipe it downstream.
- As an operator, I want to re-run any historical run with one click and tweak one parameter, so that I can iterate on thresholds quickly.
- As an operator, I want a clear partial-failure state when one analyst errors, so that I know whether the signal is based on 2 strategies or 3.

**Reviewer**
- As a reviewer, I want to open a completed run and understand the outcome from the signal page alone, so that I don't need to understand agent internals.
- As a reviewer, I want to see the full tool-call audit log for any run, so that I can verify numbers came from tools, not from the LLM.
- As a reviewer, I want a persistent notice that this system emits signals only and places no orders, so that the product's scope is unambiguous.

## 6. Information architecture

Six screens, one primary flow:

```
Run Setup ──▶ Pipeline Monitor ──▶ Run Results
                                     ├─ Opportunity Brief (Scout)
                                     ├─ Strategy Comparison (Sigma · Anchor · Drift)
                                     └─ Signal Detail (Verdict)
Run History ──▶ (any past) Run Results
```

Global elements on every screen: run selector, run status chip, "Signals only — no orders are placed. Not financial advice." persistent footer, link to run audit log.

## 7. Screens and requirements

Priorities: **P0** = cannot ship without · **P1** = fast follow · **P2** = future, design for it now.

### 7.1 Run Setup — P0

Configure and launch a run.

Requirements:
- **P0** Data input: CSV upload (`date, price_x, price_y`) with drag-and-drop; alternative ticker-pair input with lookback window.
- **P0** Validation on upload: row count, date range, missing values, non-monotonic dates. Blocking errors shown inline against the offending field; run button disabled until valid.
- **P0** Data preview: dual price chart (X and Y) plus computed spread preview so the operator can eyeball the pair before spending a run.
- **P0** Parameters panel with defaults from the spec: rolling window (30), entry |z| (2.0), exit z (0), stop |z| (3.0), fees (10 bps/leg), Donchian window (20). Every field shows its default and valid range.
- **P1** Named parameter presets (save/load).
- **P2** Multi-pair batch setup (design the data model so a run belongs to a pair, not the app).

Acceptance criteria:
- Given a CSV with a missing `price_y` column, when the operator uploads it, then the error names the missing column and the Run button stays disabled.
- Given valid data and default parameters, when the operator clicks Run, then they are navigated to the Pipeline Monitor within 1 second and the run appears in Run History immediately with status *running*.

### 7.2 Pipeline Monitor — P0

Live view of the executing crew. This is the screen that builds trust in the system.

Requirements:
- **P0** Live DAG mirroring the architecture: Scout → Maestro → (Sigma, Anchor, Drift in parallel) → Verdict → Signal. Each node shows one of four states: *pending / running / done / failed*, with state conveyed by icon + label + color (never color alone).
- **P0** Selecting a node opens its panel: streaming agent output, and a chronological tool-call feed (tool name, inputs, truncated result, duration). Maestro's panel shows delegation events instead of tool calls, and is labeled "no tools — delegation only."
- **P0** Elapsed time per agent and for the run; runs are minutes long, so progress must always be visibly moving (streaming text or last-event timestamp), never a bare spinner.
- **P0** Cancel run (confirm dialog; run marked *canceled*, partial outputs preserved and viewable).
- **P1** Token/cost counter per agent and per run.
- **P2** Live intervention (pause, inject guidance to an agent) — out of scope, but keep the event stream design compatible.

Acceptance criteria:
- Given Sigma's backtest tool throws, when the operator views the Monitor, then Sigma's node shows *failed* with the error surfaced in its panel, while Anchor and Drift continue, and the run banner states the signal will be computed from the remaining strategies.
- Given a running run, when 10 seconds pass with no new events from the active agent, then the node shows a "no output for Xs" indicator rather than appearing frozen.

### 7.3 Opportunity Brief (Scout) — P0

Scout's research verdict on the pair.

Requirements:
- **P0** Headline verdict badge: **Tradeable** or **Unsuitable**, with the triggering rule when unsuitable (e.g., "ADF p = 0.14 > 0.10").
- **P0** Statistics row: correlation, hedge ratio, ADF p-value, half-life, current z-score — each with a plain-language one-liner ("half-life 6 bars: spread mean-reverts quickly").
- **P0** Spread chart with rolling mean and ±2σ / ±3σ bands, current position marked.
- **P0** Scout's written brief rendered below the numbers, clearly attributed to the agent.
- **P1** Threshold hints: which stats are close to a guardrail boundary.

Acceptance criteria:
- Given ADF p > 0.10 or correlation < 0.5, when the run completes, then the Brief shows *Unsuitable*, the downstream Signal Detail shows HOLD, and both cite the same rule.

### 7.4 Strategy Comparison (Sigma · Anchor · Drift) — P0

The three subworker analyses, made comparable.

Requirements:
- **P0** Three strategy cards in a row, one per analyst, with identical metric layout: net return (after costs), win rate, max drawdown, number of trades, current signal state. The strategy Verdict selected is visibly marked *chosen*.
- **P0** Metrics comparison table beneath the cards (same numbers, sortable) for scanning.
- **P0** Per-strategy equity curve sparkline on the card; click expands to full chart with entry/exit markers on the spread.
- **P0** Each card links to that analyst's written report and its tool-call log.
- **P1** Parameter sensitivity mini-view: metric deltas at ±1 step of the key parameter.
- **P2** Overlay mode: all three equity curves on one chart.

Acceptance criteria:
- Given a completed run, when the operator opens Comparison, then all three strategies show the same metric set computed by `StrategyBacktestTool` (values traceable in the audit log), and exactly one card carries the *chosen* marker — or none, if the signal is HOLD.

### 7.5 Signal Detail (Verdict) — P0

The output the whole system exists for.

Requirements:
- **P0** Signal badge, large and unambiguous: LONG_X_SHORT_Y / SHORT_X_LONG_Y / HOLD / EXIT, each with a distinct icon and text label.
- **P0** Trade card: hedge ratio (with the plain reading "short 1.00 X per 0.85 Y" style), entry z, stop z, chosen strategy, timestamp, pair.
- **P0** Confidence displayed as a 0–1 meter plus the number; below 0.5 the meter carries a caution treatment.
- **P0** Verdict's rationale in full, plus the `strategy_scores` map rendered as a compact table.
- **P0** Download / copy raw `PairSignal` JSON; path to `output/signal.json` shown.
- **P0** Persistent scope banner on this screen: "Signal generation only. No orders have been or will be placed."
- **P1** Diff vs the previous run on the same pair (what changed and which input moved it).

Acceptance criteria:
- Given a HOLD caused by the suitability guardrail, when the operator opens Signal Detail, then the badge shows HOLD, the rationale cites the guardrail, and no trade card (hedge ratio / entry / stop) is rendered.
- Given any completed run, when the reviewer opens Signal Detail with no other context, then signal, rationale, chosen strategy, and confidence are all visible without scrolling on a 1440×900 display.

### 7.6 Run History & Audit — P0

Every run, forever, reproducible.

Requirements:
- **P0** Runs table: timestamp, pair, data range, signal badge, chosen strategy, confidence, status, duration. Filter by pair, signal, status.
- **P0** Row click opens that run's Results (Brief / Comparison / Signal).
- **P0** Audit log viewer per run: the `output/run_log.md` stream — every tool call's inputs and outputs, per agent, searchable.
- **P0** "Re-run" action: clones data + parameters into Run Setup, editable before launch.
- **P1** Compare two runs side by side (parameters diff + signal diff).
- **P2** Retention policy and export (CSV of runs table).

Acceptance criteria:
- Given any historical run, when the operator clicks Re-run without edits, then a new run launches with byte-identical inputs and the two runs are linked in history.

## 8. States and edge cases

- **Empty states:** first-visit Run Setup shows a sample dataset one-click option (the bundled synthetic cointegrated pair) so the first run needs zero preparation.
- **Loading:** all waits show streamed progress or last-event age; no indeterminate spinners longer than 2 seconds.
- **Unsuitable pair:** treated as a *successful* run with a HOLD outcome — informative, not an error screen.
- **Partial analyst failure:** run completes; Comparison shows the failed card in a *failed* state with error summary; Signal Detail notes the signal is based on N of 3 strategies and confidence reflects it.
- **Hierarchical-mode misbehavior (runaway delegation):** Monitor surfaces a delegation-count warning per Maestro event stream; cancel is always one click away.
- **Total failure:** run marked *failed* with the failing agent and last tool call pinned at the top of the Monitor; Re-run preserved.

## 9. Design principles and visual language

- **Numbers come from tools.** Every displayed metric links to the tool call that produced it. The UI never shows an agent-asserted number without that link — this is the product's core trust mechanism.
- **Agents are characters, outputs are facts.** Agent names (Scout, Maestro, Sigma, Anchor, Drift, Verdict) and avatars aid navigation, but metric surfaces stay neutral and dense — this is an instrument panel, not a chat app.
- **Signal semantics:** long = green + up icon, short = red + down icon, HOLD = neutral gray + pause icon, EXIT = amber + exit icon. Color is always paired with icon and text (WCAG 1.4.1); all text meets WCAG 2.1 AA contrast.
- **Desktop-first**, 1280px minimum layout; keyboard access for run, cancel, and navigation; charts get text summaries for screen readers.
- **Restraint on motion:** streaming text and state chips animate; nothing else does. Respect `prefers-reduced-motion`.
- Implementation note (non-binding): v1 can ship as Streamlit or a thin React front end over a FastAPI wrapper that streams CrewAI events (step/task callbacks) via SSE or websocket. The event stream contract matters more than the framework — design it once for the Monitor, and every other screen reads stored events.

## 10. Success metrics

Leading (first 2 weeks of use):
- Time from data upload to reviewed signal: median < 5 min (measure: run timestamps).
- Failure diagnosis time: operator identifies the failing agent in < 10 s in seeded failure tests.
- Zero runs where the operator opens raw log files outside the UI to understand an outcome (self-reported).

Lagging (first quarter):
- ≥ 80% of all pipeline runs launched via the console rather than CLI.
- Reviewer comprehension: a non-builder explains any given signal correctly using only Signal Detail (spot-check monthly).
- Iteration rate: parameter-variant re-runs per week trends up (proxy for the UI lowering experiment cost).

## 11. Open questions

- **[Engineering]** Which CrewAI event hooks (step_callback / task_callback) expose tool inputs/outputs reliably in hierarchical mode, and do we need the sequential fallback for stable Monitor events? *Blocking for 7.2.*
- **[Engineering]** Run persistence: filesystem per-run folders vs SQLite for the history table? Non-blocking, decide before 7.6.
- **[Design]** Card vs table default for Strategy Comparison on first open — needs one usability pass with the reviewer persona. Non-blocking.
- **[Owner]** Should confidence below a threshold (e.g., 0.4) visually demote the signal to an advisory style? Non-blocking, affects 7.5 treatment.
- **[Legal/compliance]** Exact disclaimer wording for the persistent footer if this is ever shown outside the team. Non-blocking for internal v1.

## 12. Phasing

- **Phase 1 (P0 core):** Run Setup → Pipeline Monitor → Signal Detail, with History storing runs. Ships when the acceptance criteria in 7.1, 7.2, 7.5, and 7.6 pass. Brief and Comparison render as simple report views.
- **Phase 2 (P0 complete + P1):** full Opportunity Brief and Strategy Comparison interactivity, presets, cost counters, run diffing.
- **Phase 3 (P2 groundwork):** multi-pair batches, comparison overlays, exports; revisit execution integration as a separate PRD with its own risk review.

Dependencies: the CrewAI project itself (agents, tools, Pydantic schema) is the upstream dependency and its event/callback surface defines what the Monitor can show — lock that contract before Phase 1 build starts.
