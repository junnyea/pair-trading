"""Audit trail: every tool call's inputs/outputs land in output/run_log.md.
Thread-safe because analyst tasks may run concurrently (async sequential mode)."""

import json
import threading
from datetime import datetime, timezone
from pathlib import Path

RUN_LOG_PATH = Path("output") / "run_log.md"

_LOCK = threading.Lock()


def start_run_log(csv_path: str, process_mode: str) -> None:
    RUN_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    header = (
        f"# Pair trading run log\n\n"
        f"- started: {datetime.now(timezone.utc).isoformat()}\n"
        f"- csv: {csv_path}\n"
        f"- process: {process_mode}\n\n"
    )
    with _LOCK:
        RUN_LOG_PATH.write_text(header)


def log_tool_call(tool_name: str, inputs: dict, output: str) -> None:
    entry = (
        f"### {datetime.now(timezone.utc).isoformat()} — {tool_name}\n\n"
        f"**inputs**\n\n```json\n{json.dumps(inputs, default=str)}\n```\n\n"
        f"**output**\n\n```json\n{output}\n```\n\n"
    )
    with _LOCK:
        RUN_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with RUN_LOG_PATH.open("a") as fh:
            fh.write(entry)
