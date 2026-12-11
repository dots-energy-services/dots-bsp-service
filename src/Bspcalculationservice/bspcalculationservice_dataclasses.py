from dataclasses import dataclass
from typing import List

@dataclass
class DayAheadDispatchOutput:
    bsp_da_x_buy : List | None = None

@dataclass
class RealTimeDispatchOutput:
    e_up : List | None = None
    e_dn : List | None = None
    buy_nrt_bsp : float | None = None
    e_prev : float | None = None

