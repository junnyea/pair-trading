"""Structured output schema for the crew's final signal."""

from typing import Literal

from pydantic import BaseModel, Field


class PairSignal(BaseModel):
    pair: str
    timestamp: str
    signal: Literal["LONG_X_SHORT_Y", "SHORT_X_LONG_Y", "HOLD", "EXIT"]
    chosen_strategy: str
    hedge_ratio: float
    entry_zscore: float
    stop_zscore: float
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: str
    strategy_scores: dict
    # Filled programmatically by main.py after the crew runs (not by the LLM):
    # per-strategy historical P&L for the configured CAPITAL and, when the
    # signal is actionable, a concrete per-leg position plan.
    capital_projection: dict | None = None
