"""Capital-based projection and position sizing. Pure module — no crewai
imports. Everything here is arithmetic on backtest results; projections are
historical extrapolations, not forecasts."""

import pandas as pd

from pair_trading.backtest import backtest_strategy

DEFAULT_CAPITAL = 100_000.0


def strategy_projection(result: dict, capital: float) -> dict:
    """What `capital` would have generated over the backtest period under one
    strategy's historical net/gross returns."""
    return {
        "strategy_name": result["strategy_name"],
        "projected_net_profit": round(capital * result["net_return"], 2),
        "projected_gross_profit": round(capital * result["gross_return"], 2),
        "fee_cost": round(capital * result["fee_drag"], 2),
        "worst_drawdown_amount": round(capital * result["max_drawdown"], 2),
        "num_trades": result["num_trades"],
        "win_rate": result["win_rate"],
    }


def position_plan(df: pd.DataFrame, strategy_name: str, capital: float,
                  hedge_ratio: float) -> dict:
    """Concrete leg sizing for `capital` at the last bar's prices.

    Spread strategies: 1 spread unit = 1 unit X + beta units Y, so
    units = capital / (px + beta*py). Ratio breakout trades equal notional
    per leg (matching the backtest's pct-change accounting).
    """
    px = float(df["price_x"].iloc[-1])
    py = float(df["price_y"].iloc[-1])
    if strategy_name == "ratio_breakout":
        units_x = (capital / 2.0) / px
        units_y = (capital / 2.0) / py
    else:
        beta = 1.0 if strategy_name == "zscore_naive" else abs(hedge_ratio)
        spread_units = capital / (px + beta * py)
        units_x = spread_units
        units_y = beta * spread_units
    return {
        "strategy_name": strategy_name,
        "capital": capital,
        "last_price_x": round(px, 4),
        "last_price_y": round(py, 4),
        "units_x": round(units_x, 4),
        "units_y": round(units_y, 4),
        "notional_x": round(units_x * px, 2),
        "notional_y": round(units_y * py, 2),
    }


def capital_projection(df: pd.DataFrame, capital: float, fee_bps: float,
                       chosen_strategy: str | None, signal: str) -> dict:
    """Full projection block for the final signal: per-strategy historical
    P&L on `capital`, plus a position plan when the signal is actionable."""
    projections = {}
    results = {}
    for name in ("zscore_naive", "zscore_hedge", "ratio_breakout"):
        results[name] = backtest_strategy(df, name, fee_bps=fee_bps)
        projections[name] = strategy_projection(results[name], capital)

    block: dict = {
        "capital": capital,
        "period": {
            "start": str(df["date"].iloc[0]),
            "end": str(df["date"].iloc[-1]),
            "bars": int(len(df)),
        },
        "per_strategy": projections,
        "note": (
            "Projected amounts apply the strategy's historical net return over "
            "the backtest period to the given capital. Past performance does "
            "not guarantee future results."
        ),
    }
    if signal in ("LONG_X_SHORT_Y", "SHORT_X_LONG_Y") and chosen_strategy in results:
        block["position_plan"] = position_plan(
            df,
            chosen_strategy,
            capital,
            results[chosen_strategy].get("hedge_ratio", 1.0),
        )
    return block
