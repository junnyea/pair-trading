"""Load-once CSV cache. The active path comes from the PAIR_CSV env var,
set by main.run() before kickoff — tools never take a path parameter."""

import os
from pathlib import Path

import pandas as pd

from pair_trading.synthetic import DEFAULT_CSV_PATH

REQUIRED_COLUMNS = ["date", "price_x", "price_y"]

_CACHE: dict[str, pd.DataFrame] = {}


def active_csv_path() -> str:
    return os.environ.get("PAIR_CSV", str(DEFAULT_CSV_PATH))


def get_active_df() -> pd.DataFrame:
    path = str(Path(active_csv_path()).resolve())
    if path not in _CACHE:
        df = pd.read_csv(path)
        missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"CSV {path} is missing columns: {missing}")
        df["date"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d")
        df = df.sort_values("date").reset_index(drop=True)
        _CACHE[path] = df
    return _CACHE[path]


def active_pair_name() -> str:
    return Path(active_csv_path()).stem
