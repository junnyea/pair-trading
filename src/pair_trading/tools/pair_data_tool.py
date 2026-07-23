import json

from crewai.tools import BaseTool
from pydantic import BaseModel

from pair_trading import audit, data_store


class PairDataInput(BaseModel):
    pass


class PairDataTool(BaseTool):
    name: str = "pair_data_tool"
    description: str = (
        "Returns row count, date range, and a 5-row tail summary of the "
        "configured pair CSV. Takes no arguments."
    )
    args_schema: type[BaseModel] = PairDataInput

    def _run(self) -> str:
        df = data_store.get_active_df()
        tail = df.tail(5).round(4).to_dict(orient="records")
        out = json.dumps(
            {
                "pair": data_store.active_pair_name(),
                "n_rows": int(len(df)),
                "first_date": df["date"].iloc[0],
                "last_date": df["date"].iloc[-1],
                "tail": tail,
            }
        )
        audit.log_tool_call(self.name, {}, out)
        return out
