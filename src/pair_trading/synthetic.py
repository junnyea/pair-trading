"""Synthetic cointegrated pair generator. Pure module — no crewai imports."""

from pathlib import Path

import numpy as np
import pandas as pd

DEFAULT_CSV_PATH = Path(__file__).resolve().parents[2] / "data" / "sample_pair.csv"


def make_pair(
    n: int = 500,
    beta: float = 1.5,
    alpha: float = 10.0,
    theta: float = 0.15,
    sigma_ou: float = 0.8,
    sigma_rw: float = 1.0,
    seed: int = 42,
    start: str = "2024-06-02",
) -> pd.DataFrame:
    """Generate a cointegrated pair: price_y is a random walk,
    price_x = alpha + beta * price_y + OU noise (half-life ~ ln2/theta bars).
    """
    rng = np.random.default_rng(seed)
    price_y = 100.0 + np.cumsum(rng.normal(0.0, sigma_rw, n))
    u = np.zeros(n)
    for t in range(1, n):
        u[t] = u[t - 1] - theta * u[t - 1] + rng.normal(0.0, sigma_ou)
    price_x = alpha + beta * price_y + u
    dates = pd.bdate_range(start=start, periods=n)
    return pd.DataFrame(
        {
            "date": dates.strftime("%Y-%m-%d"),
            "price_x": np.round(price_x, 4),
            "price_y": np.round(price_y, 4),
        }
    )


def cli() -> None:
    df = make_pair()
    DEFAULT_CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(DEFAULT_CSV_PATH, index=False)
    print(
        f"Wrote {len(df)} rows to {DEFAULT_CSV_PATH} "
        f"({df['date'].iloc[0]} .. {df['date'].iloc[-1]})"
    )


if __name__ == "__main__":
    cli()
