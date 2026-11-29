"""The form the model fills from a planner's question. Code acts on it; the model never decides a result."""
from typing import Literal

from pydantic import BaseModel, Field

CFA = Literal["ALL", "CF-N01", "CF-N02", "CF-E01", "CF-W01", "CF-S01", "CF-S02"]


class PlanParams(BaseModel):
    """The form the model fills from a planner's question. Code validates every field before anything runs."""
    horizon_months: int = Field(6, description="How many months ahead, 1 to 12")
    cfa: CFA = Field("ALL", description="C&F code: CF-N01 Gurugram, CF-N02 Lucknow, CF-E01 Kolkata, CF-W01 Bhiwandi, CF-S01 Chennai, CF-S02 Hyderabad; ALL for the whole network")
    sku: str = Field("ALL", description="An SKU code from the list given (e.g. PFL1002), or ALL")
    share_basis: Literal["last_quarter", "last_2_quarters", "last_4_quarters", "fy25"] = Field("last_2_quarters", description="Which orders set each C&F's share; fy25 = today's frozen shares")
    scheme: Literal["keep", "guard", "stop"] = Field("keep", description="keep = quarter-end schemes as today; guard = exclude 'Do not offer' stockists; stop = no quarter-end schemes")
    demand_change_pct: float = Field(0, description="Extra demand change in percent, -20 to 30")
    understood: bool = Field(True, description="False if the question is not about forecasting, allocation, dispatch or schemes")
