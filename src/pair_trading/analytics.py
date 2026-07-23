"""Pair statistics. Pure module — no crewai imports; agents never compute these."""

import math

import numpy as np
import pandas as pd
from statsmodels.tsa.stattools import adfuller

MIN_ADF_LEN = 30


def compute_correlation(px: pd.Series, py: pd.Series) -> float:
    return float(px.corr(py))


def compute_hedge_ratio(px: pd.Series, py: pd.Series) -> tuple[float, float]:
    """OLS px ~ intercept + beta * py. Returns (beta, intercept)."""
    beta, intercept = np.polyfit(py.to_numpy(), px.to_numpy(), 1)
    return float(beta), float(intercept)


def compute_spread(
    px: pd.Series, py: pd.Series, beta: float | None = None
) -> pd.Series:
    """Naive spread px - py when beta is None, else hedged residual px - beta*py."""
    if beta is None:
        return px - py
    return px - beta * py


def adf_pvalue(spread: pd.Series) -> float:
    """ADF p-value; returns 1.0 (fails safe toward HOLD) on short samples."""
    clean = spread.dropna()
    if len(clean) < MIN_ADF_LEN:
        return 1.0
    return float(adfuller(clean.to_numpy(), autolag="AIC")[1])


def compute_half_life(spread: pd.Series) -> float:
    """OU half-life via AR(1): regress delta-spread on lagged spread.
    Returns inf when the series is not mean-reverting (lambda >= 0).
    """
    s = spread.dropna()
    lagged = s.shift(1).dropna()
    delta = s.diff().dropna()
    lam = np.polyfit(lagged.to_numpy(), delta.to_numpy(), 1)[0]
    if lam >= 0:
        return math.inf
    return float(-math.log(2) / lam)


def rolling_zscore(spread: pd.Series, window: int = 30) -> pd.Series:
    mean = spread.rolling(window).mean()
    std = spread.rolling(window).std(ddof=1)
    return (spread - mean) / std.replace(0.0, np.nan)


def _round(x: float, nd: int = 4) -> float | None:
    if x is None or not math.isfinite(x):
        return None
    return round(float(x), nd)


def pair_stats_summary(df: pd.DataFrame, window: int = 30) -> dict:
    px, py = df["price_x"], df["price_y"]
    beta, intercept = compute_hedge_ratio(px, py)
    naive = compute_spread(px, py)
    residual = compute_spread(px, py, beta=beta)
    return {
        "n_rows": int(len(df)),
        "last_date": str(df["date"].iloc[-1]),
        "correlation": _round(compute_correlation(px, py)),
        "hedge_ratio": _round(beta),
        "intercept": _round(intercept),
        "adf_pvalue_naive": _round(adf_pvalue(naive)),
        "adf_pvalue_residual": _round(adf_pvalue(residual)),
        "half_life_naive": _round(compute_half_life(naive)),
        "half_life_residual": _round(compute_half_life(residual)),
        "latest_zscore_naive": _round(rolling_zscore(naive, window).iloc[-1]),
        "latest_zscore_residual": _round(rolling_zscore(residual, window).iloc[-1]),
        "zscore_window": int(window),
    }
