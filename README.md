# Dots Calculation service template
This calculation service includes BSP day-ahead scheduling and BSP real-time dispatch. 
The service wraps the optimization model in src/model/BSP.py and share available up/down flexibility to the TSO calculation service.

## Calculations

| Calculation | Purpose | Inputs | Outputs |
|---|---|---|---|
| `day_ahead_dispatch` | Solve the BSP day-ahead schedule and publish the traded amount. | Price scenarios and EV data. | `bsp_da_x_buy` |
| `real_time_dispatch` | Quantify the flexibility that BSP can provide for the current interval using the day-ahead schedule and near-RT price scenarios. | `bsp_da_x_buy` | `e_up`, `e_dn`, `buy_nrt_bsp`, `e_prev` |

`e_up` and `e_dn` are the upward and downward availability shared to the TSO. The variable `e_prev` is used to link the VB energy from previous step to the current step. 

## Data and configuration

The model reads its market data, EV data, and scenario files from `src/model/input/` and `src/model/output/scenarios/`. The current simulation selects day 2, BRP share 0.75 (BSP share 0.25), and charging efficiency 0.9 in `init_calculation_service` as default; update these information for other cases. The runtime requires Gurobi and a valid Gurobi license.
