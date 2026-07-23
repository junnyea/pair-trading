import json

from crewai.tools import BaseTool
from pydantic import BaseModel, Field

from pair_trading import audit, data_store
from pair_trading.analytics import pair_stats_summary


class PairStatsInput(BaseModel):
    pass


class PairStatsTool(BaseTool):
    name: str = "pair_stats_tool"
    description: str = (
        "Computes pair statistics from the configured CSV: correlation, OLS "
        "hedge ratio, ADF cointegration p-values, spread half-lives, and "
        "current rolling z-scores (fixed 30-bar window, matching the "
        "strategy specs) for both the naive (x-y) and hedged (x-beta*y) "
        "spreads. Takes no arguments. Null values mean not defined (e.g. "
        "infinite half-life on a non-mean-reverting spread)."
    )
    args_schema: type[BaseModel] = PairStatsInput

    def _run(self) -> str:
        df = data_store.get_active_df()
        out = json.dumps(pair_stats_summary(df, window=30))
        audit.log_tool_call(self.name, {"window": 30}, out)
        return out
