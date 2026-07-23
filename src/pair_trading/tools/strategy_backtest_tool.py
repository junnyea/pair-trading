import json
import os
from typing import Literal

from crewai.tools import BaseTool
from pydantic import BaseModel, Field

from pair_trading import audit, data_store
from pair_trading.backtest import backtest_strategy


class StrategyBacktestInput(BaseModel):
    """Only the strategy is agent-selectable. All other parameters are fixed
    by the strategy specs (window=30, entry_z=2, exit_z=0, stop_z=3,
    donchian_window=20) with fees from the FEE_BPS env var, so every
    strategy is evaluated on identical, comparable terms."""

    strategy_name: Literal["zscore_naive", "zscore_hedge", "ratio_breakout"] = Field(
        description=(
            "zscore_naive: mean reversion on the naive spread x-y; "
            "zscore_hedge: mean reversion on the OLS residual x-beta*y; "
            "ratio_breakout: Donchian channel breakout on the x/y ratio"
        )
    )


class StrategyBacktestTool(BaseTool):
    name: str = "strategy_backtest_tool"
    description: str = (
        "Runs a vectorized backtest of one pair strategy on the configured "
        "CSV, net of fees/slippage, using the fixed strategy parameters "
        "(30-bar z-window, enter |z|>=2, exit z~0, stop |z|>=3, 20-bar "
        "Donchian). Takes only strategy_name. Returns JSON with net_return, "
        "gross_return, fee_drag, win_rate, max_drawdown, num_trades, and "
        "current_signal_state (position implied at the last bar)."
    )
    args_schema: type[BaseModel] = StrategyBacktestInput

    def _run(self, strategy_name: str) -> str:
        fee_bps = float(os.environ.get("FEE_BPS", "10"))
        inputs = {"strategy_name": strategy_name, "fee_bps": fee_bps}
        df = data_store.get_active_df()
        out = json.dumps(backtest_strategy(df, strategy_name, fee_bps=fee_bps))
        audit.log_tool_call(self.name, inputs, out)
        return out
