from dataclasses import dataclass
from typing import List

@dataclass
class DayAheadDispatchOutput:
    bsp_da_x_buy : float | None = None

@dataclass
class RealTimeDispatchOutput:
    e_up : float | None = None
    e_dn : float | None = None
    buy_nrt_bsp : float | None = None
    e_prev : float | None = None

