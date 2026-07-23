"""Render output/signal.json (+ run_log.md summary) to a PDF report.

Usage:
    uv run --with fpdf2 python scripts/signal_report.py [signal.json] [out.pdf]

Defaults: output/signal.json -> output/signal_report.pdf
"""

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from fpdf import FPDF

SIGNAL_COLORS = {
    "LONG_X_SHORT_Y": (0, 110, 60),
    "SHORT_X_LONG_Y": (150, 40, 40),
    "HOLD": (120, 120, 120),
    "EXIT": (170, 110, 0),
}


def _latin(text: str) -> str:
    return str(text).encode("latin-1", "replace").decode("latin-1")


def main() -> None:
    signal_path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("output/signal.json")
    out_path = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("output/signal_report.pdf")
    sig = json.loads(signal_path.read_text())

    run_log = signal_path.parent / "run_log.md"
    tool_calls, process = None, None
    if run_log.exists():
        text = run_log.read_text()
        tool_calls = len(re.findall(r"^### ", text, flags=re.M))
        m = re.search(r"^- process: (.+)$", text, flags=re.M)
        process = m.group(1) if m else None

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.add_page()

    pdf.set_font("helvetica", "B", 18)
    pdf.cell(0, 10, "Pair Trading Signal Report", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("helvetica", "", 9)
    pdf.set_text_color(110, 110, 110)
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    meta = f"Generated {generated}  |  source: {signal_path}"
    if process:
        meta += f"  |  process: {process}"
    if tool_calls is not None:
        meta += f"  |  tool calls logged: {tool_calls}"
    pdf.cell(0, 6, _latin(meta), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)

    # Signal banner
    color = SIGNAL_COLORS.get(sig["signal"], (60, 60, 60))
    pdf.set_fill_color(*color)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("helvetica", "B", 16)
    pdf.cell(0, 12, _latin(f'  {sig["signal"]}'), new_x="LMARGIN", new_y="NEXT", fill=True)
    pdf.ln(4)
    pdf.set_text_color(0, 0, 0)

    # Key fields table
    rows = [
        ("Pair", sig.get("pair", "")),
        ("Timestamp (last bar)", sig.get("timestamp", "")),
        ("Chosen strategy", sig.get("chosen_strategy", "")),
        ("Hedge ratio", sig.get("hedge_ratio", "")),
        ("Entry z-score", sig.get("entry_zscore", "")),
        ("Stop z-score", sig.get("stop_zscore", "")),
        ("Confidence", sig.get("confidence", "")),
    ]
    pdf.set_font("helvetica", "", 11)
    for label, value in rows:
        pdf.set_font("helvetica", "B", 11)
        pdf.cell(55, 8, _latin(label), border="B")
        pdf.set_font("helvetica", "", 11)
        pdf.cell(0, 8, _latin(value), border="B", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(6)

    # Strategy scores
    pdf.set_font("helvetica", "B", 13)
    pdf.cell(0, 8, "Strategy scores (net return)", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("helvetica", "", 11)
    scores = sig.get("strategy_scores", {})
    best = max(scores, key=scores.get) if scores else None
    for name, score in scores.items():
        marker = "  <- best" if name == best else ""
        try:
            shown = f"{float(score):+.2%}"
        except (TypeError, ValueError):
            shown = str(score)
        pdf.set_font("helvetica", "B" if name == best else "", 11)
        pdf.cell(55, 7, _latin(name), border="B")
        pdf.cell(0, 7, _latin(shown + marker), border="B", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(6)

    # Capital projection
    cap = sig.get("capital_projection")
    if cap:
        pdf.set_font("helvetica", "B", 13)
        amount = f'{cap.get("capital", 0):,.0f}'
        period = cap.get("period", {})
        pdf.cell(
            0, 8,
            _latin(f'Capital projection ({amount} over {period.get("start", "?")} .. {period.get("end", "?")})'),
            new_x="LMARGIN", new_y="NEXT",
        )
        for name, proj in cap.get("per_strategy", {}).items():
            net = proj.get("projected_net_profit", 0)
            dd = proj.get("worst_drawdown_amount", 0)
            pdf.set_font("helvetica", "", 11)
            pdf.cell(55, 7, _latin(name), border="B")
            pdf.cell(
                0, 7,
                _latin(f"net {net:+,.0f}   worst drawdown {dd:,.0f}   trades {proj.get('num_trades', 0)}"),
                border="B", new_x="LMARGIN", new_y="NEXT",
            )
        plan = cap.get("position_plan")
        if plan:
            pdf.ln(2)
            pdf.set_font("helvetica", "B", 11)
            pdf.cell(0, 7, "Position plan (at last bar prices)", new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("helvetica", "", 10.5)
            pdf.multi_cell(
                0, 5.5,
                _latin(
                    f'X: {plan["units_x"]} units @ {plan["last_price_x"]} '
                    f'(notional {plan["notional_x"]:,.0f})\n'
                    f'Y: {plan["units_y"]} units @ {plan["last_price_y"]} '
                    f'(notional {plan["notional_y"]:,.0f})'
                ),
                new_x="LMARGIN", new_y="NEXT",
            )
        pdf.set_font("helvetica", "I", 8.5)
        pdf.set_text_color(110, 110, 110)
        pdf.multi_cell(0, 4.5, _latin(cap.get("note", "")), new_x="LMARGIN", new_y="NEXT")
        pdf.set_text_color(0, 0, 0)
        pdf.ln(4)

    # Rationale
    pdf.set_font("helvetica", "B", 13)
    pdf.cell(0, 8, "Rationale", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("helvetica", "", 10.5)
    pdf.multi_cell(0, 5.5, _latin(sig.get("rationale", "")))
    pdf.ln(4)

    pdf.set_font("helvetica", "I", 8.5)
    pdf.set_text_color(110, 110, 110)
    pdf.multi_cell(
        0,
        4.5,
        "Signal generation only - no order placement. Audit trail of every "
        "tool call: output/run_log.md. Not investment advice.",
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    pdf.output(str(out_path))
    print(f"Wrote {out_path}")


if __name__ == "__main__":
    main()
