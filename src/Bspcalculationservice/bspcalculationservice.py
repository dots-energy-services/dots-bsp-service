from datetime import datetime
from esdl import esdl
import helics as h
from dots_infrastructure.DataClasses import EsdlId, TimeStepInformation
from dots_infrastructure.CalculationServiceHelperFunctions import get_single_param_with_name, get_vector_param_with_name
from dots_infrastructure.Logger import LOGGER
from esdl import EnergySystem
from model.BSP import BSP
import os, pickle
from datetime import datetime
from pathlib import Path
from Bspcalculationservice.bspcalculationservice_base import BspcalculationserviceBase

class Bspcalculationservice(BspcalculationserviceBase):

    def init_calculation_service(self, energy_system: esdl.EnergySystem):
        super().init_calculation_service(energy_system)
        self.bsp = BSP()
        LOGGER.info("init calculation service")
        # for esdl_id in self.simulator_configuration.esdl_ids:
            # LOGGER.info(f"Example of iterating over esdl ids: {esdl_id}")

        self.date = 2
        self.rate = 0.75 # BRP-BSP resource allocation ratios (BRP)
        self.nuy = 0.9 # charging efficiency
        self.model_rate = 1.0 - self.rate  # BRP-BSP resource allocation ratios (BSP)

        out_file = Path(__file__).resolve().parent.parent / "model" / "output" / f"scenarios/scenarios_day_{self.date}.pkl"
        with open(out_file, 'rb') as handle:
            scenario_day = pickle.load(handle)
        self.dict_scenarios = scenario_day['dict_scenarios']
        self.dict_scenarios_near_rt = scenario_day['dict_scenarios_near_rt']
        self.data_dict = self.bsp.get_data_dict_update_day_rate(self.date, self.model_rate)
        # Get the DA results for the whole day
        self.da_results = self.bsp.get_result_DA_day(self.dict_scenarios, self.data_dict, self.date, self.nuy, self.model_rate)
        self.previous_energy = {}
        self.last_step = {}
        for esdl_id in self.simulator_configuration.esdl_ids:
            LOGGER.info(f"Example of iterating over esdl ids: {esdl_id}")
            self.previous_energy[esdl_id] = [float(self.data_dict[self.date]["EV_agg_min"][0])]
            self.last_step[esdl_id] = -1

        self.e_up_ls = []
        self.e_dn_ls = []
        self.nEV_group = 2

    def day_ahead_dispatch(self, param_dict: dict, simulation_time: datetime, time_step_number: TimeStepInformation, esdl_id: EsdlId, energy_system: EnergySystem):
        step = int(time_step_number.current_time_step_number) - 1
        self.influx_connector.set_time_step_data_point(esdl_id, "bsp_da_x_buy", simulation_time, self.da_results[self.date]['x_buy'][step]*self.nEV_group)
        print('----------bsp_da_x_buy, simulation_time', step, self.da_results[self.date]['x_buy']*self.nEV_group)
        bsp_da_x_buy_ls = [x*self.nEV_group for x in self.da_results[self.date]['x_buy']]
        return {'bsp_da_x_buy': bsp_da_x_buy_ls}
    
    def real_time_dispatch(self, param_dict : dict, simulation_time : datetime, time_step_number : TimeStepInformation, esdl_id : EsdlId, energy_system : EnergySystem):
        step = int(time_step_number.current_time_step_number) - 1
        da_res = [self.da_results[self.date]['x_buy']] #get_vector_param_with_name(param_dict, "bsp_da_x_buy")
        
        result = self.bsp.get_result_BSP_RT_step(self.data_dict, 
                                                          da_res, 
                                                          self.dict_scenarios_near_rt,
                                                          step, 
                                                          self.date, 
                                                          self.previous_energy[esdl_id],
                                                          1-self.rate)

        self.previous_energy[esdl_id].append(float(result["e_prev"]))
        self.last_step[esdl_id] = step
        self.e_up_ls.append(result["e_up"][0]*self.nEV_group)
        self.e_dn_ls.append(result["e_dn"][0]*self.nEV_group)

        self.influx_connector.set_time_step_data_point(esdl_id, "e_up", simulation_time, result["e_up"][0]*self.nEV_group)
        self.influx_connector.set_time_step_data_point(esdl_id, "e_dn", simulation_time, result["e_dn"][0]*self.nEV_group)
        self.influx_connector.set_time_step_data_point(esdl_id, "buy_nrt_bsp", simulation_time, result["buy_rt"][0]*self.nEV_group)

        return {"e_up": self.e_up_ls,
                "e_dn": self.e_dn_ls,
                "buy_nrt_bsp": float(result["buy_rt"][0])*self.nEV_group,
                "e_prev": float(result["e_prev"])}
    
if __name__ == "__main__":

    helics_simulation_executor = Bspcalculationservice()
    helics_simulation_executor.start_simulation()
    helics_simulation_executor.stop_simulation()
