"""Vectorized backtests for the three pair strategies.

Pure module — no crewai imports. Position convention: +1 = LONG_X_SHORT_Y,
-1 = SHORT_X_LONG_Y, 0 = flat. Signal generation is a light O(n) state loop
over precomputed vectorized series (entry/exit/stop logic is path-dependent);
all PnL/fee accounting is vectorized.
"""

import math

import numpy as np
import pandas as pd

from pair_trading.analytics import compute_hedge_ratio, compute_spread, rolling_zscore

STRATEGIES = ("zscore_naive", "zscore_hedge", "ratio_breakout")

SIGNAL_STATES = {1: "LONG_X_SHORT_Y", -1: "SHORT_X_LONG_Y", 0: "FLAT"}


def zscore_positions(
    z: pd.Series,
    entry_z: float = 2.0,
    exit_z: float = 0.0,
    stop_z: float = 3.0,
) -> pd.Series:
    """Mean reversion on a z-scored spread: short spread at z >= entry_z, long at
    z <= -entry_z, exit when z reverts through exit_z, stop out at |z| >= stop_z.
    After a stop, re-entry is blocked until |z| < entry_z.
    """
    pos = np.zeros(len(z), dtype=np.int8)
    state = 0
    blocked = False
    zv = z.to_numpy()
    for i, zi in enumerate(zv):
        if np.isnan(zi):
            pos[i] = state
            continue
        if blocked and abs(zi) < entry_z:
            blocked = False
        if state == 0:
            if not blocked:
                if zi >= entry_z:
                    state = -1
                elif zi <= -entry_z:
                    state = 1
        elif abs(zi) >= stop_z:
            state = 0
            blocked = True
        elif state == -1 and zi <= exit_z:
            state = 0
        elif state == 1 and zi >= -exit_z:
            state = 0
        pos[i] = state
    return pd.Series(pos, index=z.index)


def donchian_positions(ratio: pd.Series, window: int = 20) -> pd.Series:
    """Momentum breakout on the X/Y ratio: long above the prior window-bar high,
    short below the prior low, exit on a cross of the channel midline.
    Bands use shift(1) so the breakout bar is never inside its own band.
    """
    upper = ratio.rolling(window).max().shift(1)
    lower = ratio.rolling(window).min().shift(1)
    mid = (upper + lower) / 2.0
    pos = np.zeros(len(ratio), dtype=np.int8)
    state = 0
    rv, uv, lv, mv = (s.to_numpy() for s in (ratio, upper, lower, mid))
    for i in range(len(rv)):
        if np.isnan(uv[i]):
            pos[i] = state
            continue
        if state == 0:
            if rv[i] > uv[i]:
                state = 1
            elif rv[i] < lv[i]:
                state = -1
        elif state == 1 and rv[i] < mv[i]:
            state = 0
        elif state == -1 and rv[i] > mv[i]:
            state = 0
        pos[i] = state
    return pd.Series(pos, index=ratio.index)


def _trade_stats(positions: pd.Series, net_ret: pd.Series) -> tuple[int, float]:
    """Round trips: entry (0 -> +/-1, or a flip) to exit (back to 0 or flip).
    A trade wins if its summed per-bar net return is positive.
    """
    pos = positions.to_numpy()
    net = net_ret.fillna(0.0).to_numpy()
    trades: list[float] = []
    open_idx: int | None = None
    for i in range(1, len(pos)):
        if pos[i] != pos[i - 1]:
            if open_idx is not None:
                trades.append(float(net[open_idx + 1 : i + 1].sum()))
                open_idx = None
            if pos[i] != 0:
                open_idx = i
    if open_idx is not None and open_idx + 1 < len(net):
        trades.append(float(net[open_idx + 1 :].sum()))
    num = len(trades)
    win_rate = sum(1 for t in trades if t > 0) / num if num else 0.0
    return num, win_rate


def run_accounting(
    gross_ret: pd.Series, positions: pd.Series, fee_bps: float = 10.0
) -> dict:
    """gross_ret is the per-bar strategy return already signed by the held
    position. Fees: fee_bps per leg per side; each unit of position change
    trades 2 legs (a -1 -> +1 flip is 4 legs).
    """
    gross = gross_ret.fillna(0.0)
    fees = positions.diff().abs().fillna(positions.abs()) * 2.0 * fee_bps / 1e4
    net = gross - fees
    equity = (1.0 + net).cumprod()
    gross_equity = (1.0 + gross).cumprod()
    max_dd = float((equity / equity.cummax() - 1.0).min())
    num_trades, win_rate = _trade_stats(positions, net)
    net_return = float(equity.iloc[-1] - 1.0)
    gross_return = float(gross_equity.iloc[-1] - 1.0)
    return {
        "net_return": round(net_return, 6),
        "gross_return": round(gross_return, 6),
        "fee_drag": round(gross_return - net_return, 6),
        "win_rate": round(win_rate, 4),
        "max_drawdown": round(min(max_dd, 0.0), 6),
        "num_trades": num_trades,
        "current_signal_state": SIGNAL_STATES[int(positions.iloc[-1])],
    }


def backtest_strategy(
    df: pd.DataFrame,
    strategy_name: str,
    *,
    window: int = 30,
    entry_z: float = 2.0,
    exit_z: float = 0.0,
    stop_z: float = 3.0,
    donchian_window: int = 20,
    fee_bps: float = 10.0,
) -> dict:
    if strategy_name not in STRATEGIES:
        raise ValueError(
            f"Unknown strategy {strategy_name!r}; expected one of {STRATEGIES}"
        )
    px, py = df["price_x"], df["price_y"]
    extras: dict = {}

    if strategy_name in ("zscore_naive", "zscore_hedge"):
        if strategy_name == "zscore_hedge":
            beta, _ = compute_hedge_ratio(px, py)
        else:
            beta = None
        spread = compute_spread(px, py, beta=beta)
        z = rolling_zscore(spread, window)
        positions = zscore_positions(z, entry_z, exit_z, stop_z)
        notional = px + (abs(beta) if beta is not None else 1.0) * py
        gross = positions.shift(1) * spread.diff() / notional.shift(1)
        extras = {
            "hedge_ratio": round(float(beta), 4) if beta is not None else 1.0,
            "latest_zscore": _finite_or_none(z.iloc[-1]),
        }
    else:
        ratio = px / py
        positions = donchian_positions(ratio, donchian_window)
        gross = positions.shift(1) * ratio.pct_change()
        upper = ratio.rolling(donchian_window).max().shift(1)
        lower = ratio.rolling(donchian_window).min().shift(1)
        band_pos = (ratio - lower) / (upper - lower)
        extras = {
            "latest_ratio": _finite_or_none(ratio.iloc[-1]),
            "latest_ratio_band_position": _finite_or_none(band_pos.iloc[-1]),
        }

    result = run_accounting(gross, positions, fee_bps=fee_bps)
    result.update(extras)
    result["strategy_name"] = strategy_name
    result["last_date"] = str(df["date"].iloc[-1])
    result["params"] = {
        "window": window,
        "entry_z": entry_z,
        "exit_z": exit_z,
        "stop_z": stop_z,
        "donchian_window": donchian_window,
        "fee_bps": fee_bps,
    }
    return result


def _finite_or_none(x: float) -> float | None:
    x = float(x)
    return round(x, 4) if math.isfinite(x) else None
