#!/usr/bin/env python
"""Entry point for `crewai run` (== `uv run run_crew`).

CSV resolution precedence: argv[1] > PAIR_CSV env var > bundled sample.
Note `crewai run` loads .env with override=True, so a PAIR_CSV set in .env
beats a shell-exported one.
"""

import os
import sys
from pathlib import Path

from pair_trading import analytics, audit, data_store, sizing
from pair_trading.crew import PairTradingCrew
from pair_trading.schemas import PairSignal
from pair_trading.synthetic import DEFAULT_CSV_PATH

ADF_P_MAX = 0.10
CORR_MIN = 0.5


def _resolve_csv() -> Path:
    if len(sys.argv) > 1 and sys.argv[1].strip():
        path = Path(sys.argv[1])
    elif os.environ.get("PAIR_CSV", "").strip():
        path = Path(os.environ["PAIR_CSV"])
    else:
        path = DEFAULT_CSV_PATH
    path = path.resolve()
    if not path.exists():
        raise FileNotFoundError(f"Input CSV not found: {path}")
    return path


def _apply_guardrail(signal: PairSignal) -> PairSignal:
    """Programmatic backstop for the PRD guardrail, independent of the LLM."""
    df = data_store.get_active_df()
    beta, _ = analytics.compute_hedge_ratio(df["price_x"], df["price_y"])
    residual = analytics.compute_spread(df["price_x"], df["price_y"], beta)
    p = analytics.adf_pvalue(residual)
    corr = analytics.compute_correlation(df["price_x"], df["price_y"])
    if (p > ADF_P_MAX or corr < CORR_MIN) and signal.signal != "HOLD":
        return signal.model_copy(
            update={
                "signal": "HOLD",
                "chosen_strategy": "none",
                "confidence": min(signal.confidence, 0.2),
                "rationale": (
                    f"[GUARDRAIL OVERRIDE] ADF p-value={p:.4f} (max {ADF_P_MAX}), "
                    f"correlation={corr:.3f} (min {CORR_MIN}): pair unsuitable. "
                    + signal.rationale
                ),
            }
        )
    return signal


def run():
    csv_path = _resolve_csv()
    os.environ["PAIR_CSV"] = str(csv_path)
    mode = os.environ.get("CREW_PROCESS", "hierarchical")
    audit.start_run_log(str(csv_path), mode)

    result = PairTradingCrew().crew().kickoff()
    signal = result.pydantic
    if not isinstance(signal, PairSignal):
        raise RuntimeError(
            f"Crew did not return a PairSignal (got {type(signal).__name__}); "
            f"raw output:\n{result.raw}"
        )

    signal = _apply_guardrail(signal)

    capital = float(os.environ.get("CAPITAL") or sizing.DEFAULT_CAPITAL)
    fee_bps = float(os.environ.get("FEE_BPS") or 10.0)
    signal = signal.model_copy(
        update={
            "capital_projection": sizing.capital_projection(
                data_store.get_active_df(),
                capital,
                fee_bps,
                signal.chosen_strategy,
                signal.signal,
            )
        }
    )

    payload = signal.model_dump_json(indent=2)
    out_path = Path("output") / "signal.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(payload + "\n")
    print(payload)
    print(f"\nSignal written to {out_path}", file=sys.stderr)


if __name__ == "__main__":
    run()
