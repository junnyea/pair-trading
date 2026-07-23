import numpy as np
import pandas as pd
import pytest

from pair_trading.synthetic import DEFAULT_CSV_PATH, make_pair


@pytest.fixture(scope="session")
def pair_df() -> pd.DataFrame:
    return make_pair(seed=42)


@pytest.fixture(scope="session")
def bundled_df() -> pd.DataFrame:
    return pd.read_csv(DEFAULT_CSV_PATH)


@pytest.fixture(scope="session")
def flat_df() -> pd.DataFrame:
    """X/Y ratio is a decaying oscillation (period 10 < Donchian window 20),
    so every bar sits strictly inside its prior 20-bar band — no breakouts."""
    n = 200
    t = np.arange(n)
    ratio = 1.5 + 0.01 * np.exp(-t / 50) * np.sin(2 * np.pi * t / 10)
    price_y = np.full(n, 100.0)
    return pd.DataFrame(
        {
            "date": pd.bdate_range("2024-01-01", periods=n).strftime("%Y-%m-%d"),
            "price_x": price_y * ratio,
            "price_y": price_y,
        }
    )


@pytest.fixture(scope="session")
def trend_df() -> pd.DataFrame:
    """X trends up strongly against a flat Y — clean upside ratio breakout."""
    n = 200
    rng = np.random.default_rng(11)
    price_y = 100.0 + rng.normal(0.0, 0.05, n)
    price_x = 150.0 + np.linspace(0.0, 60.0, n) + rng.normal(0.0, 0.2, n)
    return pd.DataFrame(
        {
            "date": pd.bdate_range("2024-01-01", periods=n).strftime("%Y-%m-%d"),
            "price_x": price_x,
            "price_y": price_y,
        }
    )
