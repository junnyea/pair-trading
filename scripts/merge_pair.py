"""Merge two instrument OHLCV CSVs into the pair format [date, price_x, price_y].

Usage:
    uv run python scripts/merge_pair.py X.csv Y.csv out.csv [--freq 1h]

Each input needs a timestamp column (first column or one containing
'time'/'date') and a Close column. Bars are resampled to --freq using the
last close in each bucket, then inner-joined on the bucket timestamp so only
periods where both instruments traded are kept.
"""

import argparse

import pandas as pd


def load_close(path: str, freq: str) -> pd.Series:
    df = pd.read_csv(path)
    ts_col = next(
        (c for c in df.columns if "time" in c.lower() or "date" in c.lower()),
        df.columns[0],
    )
    close_col = next(c for c in df.columns if c.strip().lower() == "close")
    s = (
        df.assign(ts=pd.to_datetime(df[ts_col]))
        .set_index("ts")[close_col]
        .sort_index()
        .resample(freq)
        .last()
        .dropna()
    )
    s.name = path
    return s


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("x_csv", help="instrument for price_x")
    ap.add_argument("y_csv", help="instrument for price_y")
    ap.add_argument("out_csv")
    ap.add_argument("--freq", default="1h", help="resample frequency (default 1h)")
    args = ap.parse_args()

    x = load_close(args.x_csv, args.freq)
    y = load_close(args.y_csv, args.freq)
    pair = pd.concat([x, y], axis=1, join="inner")
    pair.columns = ["price_x", "price_y"]
    pair.index.name = "date"
    pair.reset_index().to_csv(args.out_csv, index=False)
    print(
        f"Wrote {len(pair)} {args.freq} bars to {args.out_csv} "
        f"({pair.index.min()} .. {pair.index.max()})"
    )


if __name__ == "__main__":
    main()
