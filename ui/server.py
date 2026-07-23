"""FastAPI backend for the Pair Trading Console.

Wraps the existing CrewAI workflow via ui/runner.py (which shells out to
`uv run run_crew` exactly like run.sh) and serves a React single-page app from
ui/static. It never imports or modifies the crew itself. Signals only — no
orders are placed.

Run:  ./ui.sh   (or: uv run --with fastapi --with uvicorn uvicorn ui.server:app)
"""

from __future__ import annotations

import io
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from fastapi import FastAPI, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from pair_trading import analytics  # noqa: E402
from ui import runner  # noqa: E402

app = FastAPI(title="Pair Trading Console")

STATIC_DIR = Path(__file__).resolve().parent / "static"
SAMPLE_CSV = ROOT / "data" / "sample_pair.csv"
REQUIRED_COLS = ["date", "price_x", "price_y"]


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def _clean(obj):
    """JSON-safe: replace NaN/inf with None recursively."""
    if isinstance(obj, dict):
        return {k: _clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_clean(v) for v in obj]
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    if isinstance(obj, (np.floating,)):
        f = float(obj)
        return f if math.isfinite(f) else None
    if isinstance(obj, (np.integer,)):
        return int(obj)
    return obj


def _read_csv_bytes(data: bytes) -> pd.DataFrame:
    return pd.read_csv(io.BytesIO(data))


def _validate(df: pd.DataFrame) -> list[str]:
    errors: list[str] = []
    missing = [c for c in REQUIRED_COLS if c not in df.columns]
    if missing:
        errors.append(f"Missing required column(s): {', '.join(missing)}.")
        return errors
    if len(df) < analytics.MIN_ADF_LEN:
        errors.append(f"Only {len(df)} rows; need >= {analytics.MIN_ADF_LEN}.")
    for col in ("price_x", "price_y"):
        n = int(df[col].isna().sum())
        if n:
            errors.append(f"{n} missing value(s) in '{col}'.")
    dates = pd.to_datetime(df["date"], errors="coerce")
    if dates.isna().any():
        errors.append("Some 'date' values are not parseable dates.")
    elif not dates.is_monotonic_increasing:
        errors.append("'date' column is not sorted ascending (non-monotonic).")
    return errors


def _preview_payload(df: pd.DataFrame, window: int = 30) -> dict:
    dates = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d").tolist()
    beta, _ = analytics.compute_hedge_ratio(df["price_x"], df["price_y"])
    spread = analytics.compute_spread(df["price_x"], df["price_y"], beta)
    z = analytics.rolling_zscore(spread, window)
    return _clean({
        "rows": len(df),
        "date_start": dates[0],
        "date_end": dates[-1],
        "missing": int(df[["price_x", "price_y"]].isna().sum().sum()),
        "beta": round(float(beta), 4),
        "series": {
            "dates": dates,
            "price_x": df["price_x"].tolist(),
            "price_y": df["price_y"].tolist(),
            "spread": spread.tolist(),
            "zscore": z.tolist(),
        },
    })


def _brief_payload(df: pd.DataFrame, window: int = 30) -> dict:
    stats = analytics.pair_stats_summary(df, window)
    corr = stats["correlation"]
    adf = stats["adf_pvalue_residual"]
    unsuitable_rules = []
    if adf is not None and adf > 0.10:
        unsuitable_rules.append(f"ADF p = {adf} > 0.10")
    if corr is not None and corr < 0.5:
        unsuitable_rules.append(f"correlation = {corr} < 0.5")
    beta = stats["hedge_ratio"] or 1.0
    spread = analytics.compute_spread(df["price_x"], df["price_y"], beta)
    mean = spread.rolling(window).mean()
    std = spread.rolling(window).std()
    dates = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d").tolist()
    return _clean({
        "stats": stats,
        "tradeable": len(unsuitable_rules) == 0,
        "rules": unsuitable_rules,
        "bands": {
            "dates": dates,
            "spread": spread.tolist(),
            "mean": mean.tolist(),
            "upper2": (mean + 2 * std).tolist(),
            "lower2": (mean - 2 * std).tolist(),
            "upper3": (mean + 3 * std).tolist(),
            "lower3": (mean - 3 * std).tolist(),
        },
    })


# --------------------------------------------------------------------------- #
# API
# --------------------------------------------------------------------------- #
@app.post("/api/validate")
async def validate(file: UploadFile | None = None):
    data = await file.read() if file else SAMPLE_CSV.read_bytes()
    try:
        df = _read_csv_bytes(data)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, f"Could not read CSV: {exc}")
    errors = _validate(df)
    payload = {"errors": errors, "valid": not errors,
               "name": file.filename if file else "sample_pair.csv"}
    if not errors:
        payload["preview"] = _preview_payload(df)
    return JSONResponse(_clean(payload))


@app.get("/api/sample")
async def sample():
    df = _read_csv_bytes(SAMPLE_CSV.read_bytes())
    return JSONResponse(_clean({
        "name": "sample_pair.csv", "valid": True, "errors": [],
        "preview": _preview_payload(df),
        "csv": SAMPLE_CSV.read_text(),
    }))


@app.post("/api/runs")
async def start_run(
    file: UploadFile | None = None,
    csv_text: str | None = Form(default=None),
    name: str = Form(default="pair"),
    process: str = Form(default="hierarchical"),
    fee_bps: float = Form(default=10.0),
    capital: float = Form(default=100000.0),
):
    if file is not None:
        data = await file.read()
        stem = Path(file.filename).stem
    elif csv_text:
        data = csv_text.encode()
        stem = Path(name).stem
    else:
        data = SAMPLE_CSV.read_bytes()
        stem = "sample_pair"

    try:
        df = _read_csv_bytes(data)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, f"Could not read CSV: {exc}")
    errors = _validate(df)
    if errors:
        raise HTTPException(400, "; ".join(errors))

    df["date"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d")
    tmp = ROOT / "output" / f"_{stem}.csv"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(tmp, index=False)

    params = {**runner.DEFAULT_PARAMS, "process": process, "fee_bps": fee_bps,
              "capital": capital}
    handle = runner.start_run(tmp, params)
    return {"run_id": handle.run_id}


@app.get("/api/runs")
async def list_runs():
    return _clean(runner.list_runs())


@app.get("/api/runs/{run_id}")
async def get_run(run_id: str):
    meta = runner.poll_run(run_id)
    if not meta:
        raise HTTPException(404, "run not found")
    log = runner.read_log(run_id)
    calls = runner.parse_tool_calls(log)
    signal = runner.read_signal(run_id)
    return _clean({"meta": meta, "signal": signal, "calls": calls})


@app.get("/api/runs/{run_id}/brief")
async def get_brief(run_id: str):
    csv = runner.input_csv_path(run_id)
    if not csv.exists():
        raise HTTPException(404, "input not found")
    return JSONResponse(_brief_payload(pd.read_csv(csv)))


@app.get("/api/runs/{run_id}/comparison")
async def get_comparison(run_id: str):
    metrics = runner.strategy_metrics(runner.read_log(run_id))
    signal = runner.read_signal(run_id)
    return _clean({
        "metrics": metrics,
        "chosen": signal.get("chosen_strategy") if signal else None,
    })


@app.get("/api/runs/{run_id}/log")
async def get_log(run_id: str):
    return {"log": runner.read_log(run_id)}


@app.get("/api/runs/{run_id}/params")
async def get_params(run_id: str):
    return _clean(runner.read_params(run_id))


@app.get("/api/runs/{run_id}/input.csv")
async def get_input(run_id: str):
    csv = runner.input_csv_path(run_id)
    if not csv.exists():
        raise HTTPException(404, "not found")
    return FileResponse(csv, media_type="text/csv")


@app.post("/api/runs/{run_id}/cancel")
async def cancel(run_id: str):
    runner.cancel_run(run_id)
    return {"ok": True}


# static SPA (mounted last so /api wins)
if STATIC_DIR.exists():
    app.mount("/", StaticFiles(directory=str(STATIC_DIR), html=True), name="static")
