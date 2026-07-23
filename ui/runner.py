"""Run management for the Pair Trading Console UI.

Wraps the existing crew exactly the way run.sh does — sources .env, sets
CREW_PROCESS / FEE_BPS, and shells out to `uv run run_crew <csv>` — without
importing or modifying the crew. Each launch gets its own folder under
output/runs/<run_id>/ so history is reproducible.

The crew writes to the fixed paths output/signal.json and output/run_log.md
(we do not change that); this module tails run_log.md live for the Monitor and
snapshots both files into the run folder on completion.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = PROJECT_ROOT / "output"
RUNS_DIR = OUTPUT_DIR / "runs"
LIVE_SIGNAL = OUTPUT_DIR / "signal.json"
LIVE_LOG = OUTPUT_DIR / "run_log.md"

# Strategy-spec parameters are fixed inside the crew's tools; only these two are
# actually wired through to a run (via env, same as run.sh). The rest are shown
# in the UI as read-only spec defaults.
DEFAULT_PARAMS = {
    "process": "hierarchical",  # CREW_PROCESS
    "fee_bps": 10.0,            # FEE_BPS
    "capital": 100000.0,        # CAPITAL (projection block in the signal)
    # read-only spec defaults (informational; fixed in strategy tools):
    "rolling_window": 30,
    "entry_z": 2.0,
    "exit_z": 0.0,
    "stop_z": 3.0,
    "donchian_window": 20,
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _load_dotenv() -> dict[str, str]:
    """Mirror run.sh: source .env into the child environment."""
    env: dict[str, str] = {}
    dotenv = PROJECT_ROOT / ".env"
    if not dotenv.exists():
        return env
    for line in dotenv.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        env[key.strip()] = val.strip().strip('"').strip("'")
    return env


@dataclass
class RunHandle:
    run_id: str
    folder: Path
    proc: subprocess.Popen | None = None
    stderr_lines: list[str] = field(default_factory=list)


# Live Popen handles for runs started by this server process. poll_run() needs
# the Popen to reap the child on exit — a finished-but-unreaped child is a
# zombie, and os.kill(pid, 0) still "succeeds" on zombies, which would leave
# the run stuck in "running" forever.
_HANDLES: dict[str, RunHandle] = {}


def new_run_id() -> str:
    return datetime.now(timezone.utc).strftime("run_%Y%m%d_%H%M%S")


def start_run(csv_path: Path, params: dict) -> RunHandle:
    """Launch the crew as a subprocess against csv_path with the given params."""
    run_id = new_run_id()
    folder = RUNS_DIR / run_id
    folder.mkdir(parents=True, exist_ok=True)

    # Snapshot the exact input so the run is reproducible.
    input_csv = folder / "input.csv"
    shutil.copyfile(csv_path, input_csv)

    (folder / "params.json").write_text(json.dumps(params, indent=2))
    meta = {
        "run_id": run_id,
        "started": _now(),
        "status": "running",
        "pair": input_csv.stem if input_csv.stem != "input" else csv_path.stem,
        "source_name": csv_path.name,
        "process": params.get("process", "hierarchical"),
    }
    _write_meta(folder, meta)

    # Reset live files so the Monitor tails only this run.
    LIVE_LOG.parent.mkdir(parents=True, exist_ok=True)
    if LIVE_LOG.exists():
        LIVE_LOG.unlink()
    if LIVE_SIGNAL.exists():
        LIVE_SIGNAL.unlink()

    env = os.environ.copy()
    env.update(_load_dotenv())
    env["CREW_PROCESS"] = params.get("process", "hierarchical")
    env["FEE_BPS"] = str(params.get("fee_bps", 10.0))
    env["CAPITAL"] = str(params.get("capital", 100000.0))
    env["PAIR_CSV"] = str(input_csv)

    log_out = (folder / "process.log").open("w")
    proc = subprocess.Popen(
        ["uv", "run", "run_crew", str(input_csv)],
        cwd=str(PROJECT_ROOT),
        env=env,
        stdout=log_out,
        stderr=subprocess.STDOUT,
    )
    (folder / "pid").write_text(str(proc.pid))
    handle = RunHandle(run_id=run_id, folder=folder, proc=proc)
    _HANDLES[run_id] = handle
    return handle


def cancel_run(run_id: str) -> None:
    folder = RUNS_DIR / run_id
    pid_file = folder / "pid"
    if pid_file.exists():
        try:
            os.kill(int(pid_file.read_text().strip()), signal.SIGTERM)
        except (ProcessLookupError, ValueError):
            pass
    handle = _HANDLES.pop(run_id, None)
    if handle is not None and handle.proc is not None:
        try:
            handle.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            handle.proc.kill()
            handle.proc.wait(timeout=5)
    meta = read_meta(run_id)
    if meta and meta.get("status") == "running":
        meta["status"] = "canceled"
        meta["finished"] = _now()
        _write_meta(folder, meta)
    _snapshot_live(folder)


def poll_run(run_id: str) -> dict:
    """Check a running run; when the process exits, finalize + snapshot.
    Returns the (possibly updated) meta dict."""
    folder = RUNS_DIR / run_id
    meta = read_meta(run_id)
    if not meta:
        return {}
    if meta.get("status") != "running":
        return meta

    exit_code: int | None = None
    handle = _HANDLES.get(run_id)
    if handle is not None and handle.proc is not None:
        # proc.poll() also reaps the child, so it never lingers as a zombie.
        alive = handle.proc.poll() is None
        exit_code = handle.proc.returncode
    else:
        # Run predates this server process (restart): fall back to the pid file.
        pid = int((folder / "pid").read_text().strip()) if (folder / "pid").exists() else None
        alive = pid is not None and _pid_alive(pid)
    # Sync the live log into the folder as the run progresses.
    _snapshot_live(folder, log_only=True)

    if alive:
        return meta

    _HANDLES.pop(run_id, None)
    # Process finished — determine success from signal.json presence + validity.
    _snapshot_live(folder)
    sig = read_signal(run_id)
    meta["finished"] = _now()
    meta["duration_s"] = _duration_seconds(meta)
    if exit_code is not None:
        meta["exit_code"] = exit_code
    if sig:
        meta["status"] = "completed"
        meta["signal"] = sig.get("signal")
        meta["chosen_strategy"] = sig.get("chosen_strategy")
        meta["confidence"] = sig.get("confidence")
    else:
        meta["status"] = "failed"
    _write_meta(folder, meta)
    return meta


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    # os.kill(pid, 0) succeeds for zombies; check the state to be sure.
    try:
        out = subprocess.run(
            ["ps", "-o", "state=", "-p", str(pid)],
            capture_output=True,
            text=True,
            timeout=5,
        ).stdout.strip()
        return bool(out) and not out.startswith("Z")
    except Exception:
        return True


def _duration_seconds(meta: dict) -> float | None:
    try:
        start = datetime.fromisoformat(meta["started"])
        end = datetime.fromisoformat(meta.get("finished", _now()))
        return round((end - start).total_seconds(), 1)
    except Exception:
        return None


def _snapshot_live(folder: Path, log_only: bool = False) -> None:
    if LIVE_LOG.exists():
        shutil.copyfile(LIVE_LOG, folder / "run_log.md")
    if not log_only and LIVE_SIGNAL.exists():
        shutil.copyfile(LIVE_SIGNAL, folder / "signal.json")


def _write_meta(folder: Path, meta: dict) -> None:
    (folder / "meta.json").write_text(json.dumps(meta, indent=2))


def read_meta(run_id: str) -> dict | None:
    f = RUNS_DIR / run_id / "meta.json"
    if not f.exists():
        return None
    try:
        return json.loads(f.read_text())
    except json.JSONDecodeError:
        return None


def read_signal(run_id: str) -> dict | None:
    for name in ("signal.json",):
        f = RUNS_DIR / run_id / name
        if f.exists():
            try:
                return json.loads(f.read_text())
            except json.JSONDecodeError:
                return None
    # fall back to live during an in-flight run
    if LIVE_SIGNAL.exists():
        try:
            return json.loads(LIVE_SIGNAL.read_text())
        except json.JSONDecodeError:
            return None
    return None


def read_log(run_id: str) -> str:
    f = RUNS_DIR / run_id / "run_log.md"
    if f.exists():
        return f.read_text()
    if LIVE_LOG.exists():
        return LIVE_LOG.read_text()
    return ""


def read_params(run_id: str) -> dict:
    f = RUNS_DIR / run_id / "params.json"
    if f.exists():
        try:
            return json.loads(f.read_text())
        except json.JSONDecodeError:
            pass
    return dict(DEFAULT_PARAMS)


def input_csv_path(run_id: str) -> Path:
    return RUNS_DIR / run_id / "input.csv"


def list_runs() -> list[dict]:
    if not RUNS_DIR.exists():
        return []
    metas = []
    for d in sorted(RUNS_DIR.iterdir(), reverse=True):
        if d.is_dir():
            m = read_meta(d.name)
            if m:
                metas.append(m)
    return metas


# ---- run_log.md parsing (audit → structured feed) ---------------------------

_ENTRY_RE = re.compile(
    r"^### (?P<ts>\S+) — (?P<tool>\S+)\s*\n\n"
    r"\*\*inputs\*\*\n\n```json\n(?P<inputs>.*?)\n```\n\n"
    r"\*\*output\*\*\n\n```json\n(?P<output>.*?)\n```",
    re.DOTALL | re.MULTILINE,
)

# tool name → which pipeline agent it belongs to
_TOOL_AGENT = {
    "pair_data_tool": "Scout",
    "pair_stats_tool": "Scout",
    "strategy_backtest_tool": "Analysts",
}


def parse_tool_calls(log_text: str) -> list[dict]:
    calls = []
    for m in _ENTRY_RE.finditer(log_text):
        raw_in = m.group("inputs")
        raw_out = m.group("output")
        try:
            inputs = json.loads(raw_in)
        except json.JSONDecodeError:
            inputs = raw_in
        strategy = inputs.get("strategy_name") if isinstance(inputs, dict) else None
        calls.append(
            {
                "ts": m.group("ts"),
                "tool": m.group("tool"),
                "agent": _TOOL_AGENT.get(m.group("tool"), "?"),
                "inputs": inputs,
                "strategy": strategy,
                "output": raw_out,
            }
        )
    return calls


def input_dataframe(run_id: str):
    import pandas as pd

    return pd.read_csv(input_csv_path(run_id))


def strategy_metrics(log_text: str) -> dict[str, dict]:
    """Extract the latest strategy_backtest_tool output per strategy for the
    comparison table."""
    out: dict[str, dict] = {}
    for call in parse_tool_calls(log_text):
        if call["tool"] != "strategy_backtest_tool":
            continue
        try:
            data = json.loads(call["output"])
        except json.JSONDecodeError:
            continue
        name = data.get("strategy_name") or call.get("strategy")
        if name:
            out[name] = data
    return out
