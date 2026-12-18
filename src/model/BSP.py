import numpy as np
import pandas as pd
import gurobipy as gp
from gurobipy import GRB
from pathlib import Path

data_path = Path(__file__).resolve().parent.parent / "model" / "input" / "data_combine_15p_with_imb_vol_and_new_reg_states.csv"
data_ev = Path(__file__).resolve().parent.parent / "model" / "input" / "VB_data.csv"

price_data = pd.read_csv(data_path)
price_data = price_data[:-96]
price_data['Date'] = pd.to_datetime(price_data['Date'])
price_data['day_in_year'] = price_data['Date'].dt.dayofyear
data_EV_1_year = pd.read_csv(data_ev).drop(columns=['Unnamed: 0'])
ls_low = list(data_EV_1_year['lowbound'])
ls_up = list(data_EV_1_year['upbound'])
e_arr_ls = list(data_EV_1_year['e_arr'])
e_dep_ls = list(data_EV_1_year['e_dep'])
n_ev_charge = list(data_EV_1_year['nEV_charge'])
nuy = 0.9 # Charging efficiency

options = {
    "WLSACCESSID": "df40436a-f4d5-4f1f-91ce-24c28af03452",
    "WLSSECRET": "f5bf2af6-91c7-4dfb-8d8f-9a62678e30b7",
    "LICENSEID": 2583709
}

env = gp.Env(params=options)

class BSP:
    def __init__(self):
        self.da_price  = None
        self.brp_price = 30
        self.prosumer_price = 85 

    def get_result_BSP_RT_step(self,data_dict, da_res,dict_scenarios_near_rt,step, day, Eprev_ls,rate):
        """Calculate and return the real time optimization result for the selected step.
        - data_dict containts EV data
        - da_res containts DA traded volume
        - dict_scenarios_near_rt containts price scenarios
        - Eprev_ls containts VB energy from previous step
        - rate is the resouce allocation ratio between BRP and BSP
        """
        # Buy DA 
        e_buy = da_res[0]

        e_buy_rt_ls = []
        ev_energy_rt = []
        e_up_ls = []
        e_dn_ls = []
        Obj_ls = []
        obj = 0
        t = step%96

        # single price  
        model,[EV_Energy_rt,e_buy_rt,e_up,e_dn,val_next_step] = self.ev_dispatch_BSP_RT_step(t, e_buy, data_dict, day, Eprev_ls,dict_scenarios_near_rt,rate)
        model.setParam("OutputFlag", 0)
        model.optimize()

        e_buy_rt_ls.append(e_buy_rt[t].x)
        ev_energy_rt.append(EV_Energy_rt[t].x)
        Eprev_ls = EV_Energy_rt[t].x
        e_up_ls.append(e_up[t].x)
        e_dn_ls.append(e_dn[t].x)
        obj = val_next_step.getValue()
        Obj_ls.append(model.ObjVal)

        dict_res_RT = {'buy_rt':e_buy_rt_ls,
                       'buy_da':e_buy, 
                       'e_ev':ev_energy_rt, 
                       'obj': obj ,
                       'e_up':e_up_ls,
                       'e_dn':e_dn_ls, 
                       'Obj':Obj_ls, 
                       'e_prev': Eprev_ls}

        return dict_res_RT

    def ev_dispatch_BSP_RT_step(self,T, e_buy,data_dict, day, Eprev_ls,dict_scenarios_near_rt,rate):
        """Build and solve the RT ev-dispatch optimization for current step, look ahead from step T until the last step."""
        self.da_price = data_dict[day]['da_price']
        balance_price_sr_up = data_dict[day]['balance_price_sr_up']
        balance_price_sr_up_T = balance_price_sr_up[T]
        balance_price_sr_down = data_dict[day]['balance_price_sr_down']
        balance_price_sr_down_T = balance_price_sr_down[T]
        EV_charge_power_max = data_dict[day]['EV_charge_power_max']
        T_range = np.arange(T,96,1)
        EV_agg_max = data_dict[day]['EV_agg_max']
        EV_agg_min = data_dict[day]['EV_agg_min']
        E_arr = data_dict[day]['E_arr']
        E_dep = data_dict[day]['E_dep']

        emax_100  = 11/4*100*rate
        emin_100 = - emax_100

        Scenarios = np.arange(1, len(dict_scenarios_near_rt[day].keys())+1,1)

        model = gp.Model(env=env)
        e_buy_rt = model.addVars(T_range, lb=emin_100, ub=0, name="E_buy") #kwh
        # Only allow underbidding (real-time exceed Day previous commitment)

        EVenergy_rt = model.addVars(T_range, lb=0, name="EVenergy") #kwh

        e_up = model.addVars(T_range, lb=0, ub=emax_100, name="delta_E_up") #kwh, consume less (surplus) than DA schedule, aFRR
        e_dn = model.addVars(T_range, lb=emin_100, ub=0, name="delta_E_dn") #kwh, consume more (shortage) than DA schedule, aFRR
        
        # Binary variables
        v = model.addVars(T_range, vtype=gp.GRB.BINARY, name="v")

        # near RT, use price from scenarios
        obj = gp.quicksum(e_buy_rt[t]/1000 * (self.da_price[t]-self.prosumer_price) for t in T_range) +\
                gp.quicksum(dict_scenarios_near_rt[day][s]['prob']*gp.quicksum(e_up[t]/1000 * dict_scenarios_near_rt[day][s]['pr_up'][t] + \
                                e_dn[t]/1000 * dict_scenarios_near_rt[day][s]['pr_dn'][t] for t in T_range) 
                                for s in Scenarios)
        
        val_next = e_up[T]/1000  * balance_price_sr_up_T +\
                    e_dn[T]/1000  * balance_price_sr_down_T +\
                    e_buy_rt[T]/1000  * (self.da_price[T]-self.prosumer_price)
        
        

        # Set the objective
        model.setObjective(obj, sense = gp.GRB.MAXIMIZE) 

        for t in T_range: 
            # Additional constraints
            model.addConstr(e_dn[t] + e_up[t] == e_buy_rt[t] - e_buy[t], name=f"Delta_e_down_rt_{t}")

            model.addConstr((e_buy[t] + e_dn[t])*4 >= -EV_charge_power_max[t], name=f"Ebuy_constraint_short{t}") # kw

            model.addConstr(EVenergy_rt[t] <= EV_agg_max[t], name=f"EV_energy_max{t}") #kwh  
            model.addConstr(EVenergy_rt[t] >= EV_agg_min[t], name=f"EV_energy_min{t}") #kwh

            model.addConstr(e_up[t]*4 <= EV_charge_power_max[t]* v[t], name=f"Dn_limit_{t}")  
            model.addConstr(e_dn[t]*4 >= -EV_charge_power_max[t]* (1-v[t]), name=f"Up_limit_{t}") 

            if t == 0:
                model.addConstr(EVenergy_rt[t] == Eprev_ls[0] + E_arr[t] - (e_buy[t]+e_dn[t])*0.9 - e_up[t], name=f'EVenergy_t_0') 
            if t==T and t!=0:
                model.addConstr(EVenergy_rt[t] == Eprev_ls[-1] + E_arr[t] - E_dep[t-1] - (e_buy[t]+e_dn[t])*0.9 - e_up[t] , name=f'EVenergy_t_T') 
            if t>T:
                model.addConstr(EVenergy_rt[t] == EVenergy_rt[t-1] + E_arr[t] - E_dep[t-1] - (e_buy[t]+e_dn[t])*0.9 - e_up[t]  ,name=f'EVenergy_t_{t}')
            
        return model,[EVenergy_rt,e_buy_rt,e_up,e_dn,val_next]

    def get_result_DA_day(self,dict_scenarios,data_dict,day,nuy,rate):
        """Calculate and return the DA schedule for the whole day"""
        dict_res_day = {}
        T_range = data_dict[day]['T_range']
        dict_scens = dict_scenarios[day]
        model,[EV_Energy_sol,delta_e_buy_surplus, delta_e_buy_shortage,delta, e_buy],EP, cvar,zeta = self.ev_dispatch_gurobi_BRP(nuy, T_range,dict_scens,data_dict,day,rate)
            
        model.setParam("OutputFlag", 0)
        model.optimize()
        if model.Status == gp.GRB.OPTIMAL:
            print(f"Optimal Objective Value: {model.ObjVal}")
        else:
            print("The model is infeasible!")

        X_BUY = [e_buy[t].x for t in T_range]
        delta_shortage = [delta_e_buy_shortage[t].x for t in T_range]
        delta_surplus = [delta_e_buy_surplus[t].x for t in T_range]
        delta_ls = [delta[t].x for t in T_range]
        energy_ls = [EV_Energy_sol[t].x for t in T_range]
        dict_res_day[day] = {'Obj':model.ObjVal,'cvar':cvar.x,'var':zeta.x,'x_buy':X_BUY,'delta_suplus':delta_surplus, 'delta_shortage':delta_shortage, 'delta':delta_ls, 'energy': energy_ls}
        return dict_res_day

    def ev_dispatch_gurobi_BRP(self,nuy, T_range, dict_scens,data_dict,day,rate):
        """Build and solve the DA ev-dispatch optimization model for the whole next day."""
        EV_charge_power_max = data_dict[day]['EV_charge_power_max']
        EV_agg_max =  data_dict[day]['EV_agg_max']
        EV_agg_min =  data_dict[day]['EV_agg_min']
        E_arr = data_dict[day]['E_arr']
        E_dep =  data_dict[day]['E_dep']
        da_price = data_dict[day]['da_price']
        E0 = EV_agg_min[0]
        prosumer_price = 85 
        emax_100  = 11/4*100*rate
        emin_100 = - emax_100
        Scenarios = dict_scens.keys()
        probability = 1/len(Scenarios)

        model = gp.Model(env=env)
        e_buy = model.addVars(T_range, lb=emin_100, ub=0, name="E_DA") #kwh
        EVenergy = model.addVars(T_range,  lb=0, name="EVenergy") #kwh
        delta_e_buy_surplus = model.addVars(T_range, lb=0, ub=emax_100, name="delta_E_surplus") #kwh, consume less (surplus) than DA schedule/surplus
        delta_e_buy_shortage = model.addVars(T_range, lb=emin_100, ub=0, name="delta_E_shortage") #kwh, consume more (shortage) than DA schedule/shortage
        delta = model.addVars(T_range, lb=-GRB.INFINITY, name="delta")
        w = model.addVars(T_range, vtype=gp.GRB.BINARY, name="w")

        zeta = model.addVar(vtype=gp.GRB.CONTINUOUS, name="zeta")
        cvar  = model.addVar(vtype=gp.GRB.CONTINUOUS, name="cvar")
        EP = model.addVar(vtype=gp.GRB.CONTINUOUS, name="Expected_profit")

        obj = probability*gp.quicksum(gp.quicksum(e_buy[t]/1000 * (dict_scens[s]['pr_da'][t]-prosumer_price) for t in T_range) for s in Scenarios) 
            
        # Set the objective
        model.setObjective(obj , sense = gp.GRB.MAXIMIZE)

        # Add the constraints to the model
        for s in Scenarios:
            for t in T_range:
                model.addConstr((e_buy[t])*4 >= -EV_charge_power_max[t]*w[t], name=f"Ebuy_constraint_max{t}_{s}") # kw
                model.addConstr((e_buy[t])*4 <= 0, name=f"Ebuy_constraint_min{t}_{s}")

                model.addConstr(EVenergy[t] <= EV_agg_max[t], name=f"EV_energy_max{t}_{s}") #kwh  
                model.addConstr(EVenergy[t] >= EV_agg_min[t], name=f"EV_energy_min{t}_{s}") #kwh  
                if t==0:
                    model.addConstr(EVenergy[t] == E0 + E_arr[t] - (e_buy[t])*nuy, name=f'EVenergy_t_0_{s}')
                if t>0:
                    model.addConstr(EVenergy[t] == EVenergy[t-1] + E_arr[t] - E_dep[t-1] - (e_buy[t])*nuy, name=f'EVenergy_t_{t}_{s}')
            

        return model,[EVenergy,delta_e_buy_surplus,delta_e_buy_shortage,delta, e_buy], EP, cvar,zeta

    def get_data_dict_update_day_rate(self,day,rate):
        """Return the dictionary of EV data."""
        data_dict_day = {}
        da_price = list(price_data[(price_data['day_in_year']==day)]['DA_price']) 
        balance_price_sr_up = list(price_data[(price_data['day_in_year']==day)]['To regulate up'])
        balance_price_sr_down = list(price_data[(price_data['day_in_year']==day)]['To regulate down'])
        Regulation_state = list(price_data[(price_data['day_in_year']==day)]['Regulation state new 2'])
        if day >= 363:
            i = 362
        else:
            i = day

        T_start = 96*(i)
        T_end = 96*(i+1)
        EV_charge_power_max = [x*11*rate for x in n_ev_charge[T_start:T_end]]
        T_range = np.arange(0, T_end-T_start, 1)
        EV_agg_max = [x*rate for x in ls_up[T_start:T_end]]
        EV_agg_min = [x*rate for x in ls_low[T_start:T_end]]
        E_arr = [x*rate for x in e_arr_ls[T_start:T_end]]
        E_dep = [x*rate for x in e_dep_ls[T_start:T_end]]
        
        data_dict_day[day] = {'da_price':da_price,'balance_price_sr_up': balance_price_sr_up,
                        'balance_price_sr_down':balance_price_sr_down,
                        'EV_charge_power_max': EV_charge_power_max,
                        'T_range':T_range, 
                        'EV_agg_max': EV_agg_max,
                        'EV_agg_min':EV_agg_min,
                        'E_arr':E_arr,
                        'E_dep':E_dep,
                        'Regulation_state':Regulation_state}
        return data_dict_day