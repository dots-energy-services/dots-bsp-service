from datetime import datetime
import unittest
from dots_infrastructure.DataClasses import SimulatorConfiguration
from esdl.esdl_handler import EnergySystemHandler
import helics as h

from dots_infrastructure import CalculationServiceHelperFunctions
from Bspcalculationservice.bspcalculationservice import Bspcalculationservice
from dots_infrastructure.DataClasses import TimeStepInformation

from unittest.mock import Mock
from unittest.mock import patch

BROKER_TEST_PORT = 23404
START_DATE_TIME = datetime(2024, 1, 1, 0, 0, 0)
SIMULATION_DURATION_IN_SECONDS = 960
TEST_ID = "test-id"

def simulator_environment_e_connection():
    return SimulatorConfiguration("EConnection", [TEST_ID], "Mock-Econnection", "127.0.0.1", BROKER_TEST_PORT, "test-id", SIMULATION_DURATION_IN_SECONDS, START_DATE_TIME, "test-host", "test-port", "test-username", "test-password", "test-database-name", h.HelicsLogLevel.DEBUG, ["PVInstallation", "EConnection"])

class Test(unittest.TestCase):
    def setUp(self):
        CalculationServiceHelperFunctions.get_simulator_configuration_from_environment = simulator_environment_e_connection
        esh = EnergySystemHandler()
        esh.load_file("test.esdl")
        self.energy_system = esh.get_energy_system()

    def test_example(self):
        print('--- Test DA dispatch ---')
        service = Bspcalculationservice()
        service.influx_connector = Mock(spec=service.influx_connector)
        service.init_calculation_service(self.energy_system)
        
        service.model_rate = 0.5
        # service.date = 2

        with patch.object(service.influx_connector, "set_time_step_data_point") as write_point:
            for i in range(0,10):
                time_step_info = TimeStepInformation(i+1, 96)
                da_dict_res = service.day_ahead_dispatch({}, 
                                            datetime(2024,1,1),
                                            time_step_info, 
                                            TEST_ID, 
                                            self.energy_system)
                
                print('--- da_dict_res step: ', da_dict_res['bsp_da_x_buy'][:10], '\n--- time_step_info: ', time_step_info)
            write_point.assert_called_with(
                TEST_ID, "bsp_da_x_buy", datetime(2024, 1, 1), da_dict_res["bsp_da_x_buy"][9]) #loading_dual

    def test_real_time_dispatch(self):
        print('--- Test RT dispatch ---')
        service = Bspcalculationservice()
        service.init_calculation_service(self.energy_system)
        service.influx_connector = Mock(spec=service.influx_connector)
        service.model_rate = 0.5

        da_dict_res = service.day_ahead_dispatch({}, 
                                                 datetime(2024,1,1),
                                                 TimeStepInformation(1, 96), 
                                                 TEST_ID, 
                                                 self.energy_system)
        with patch.object(service.influx_connector, "set_time_step_data_point") as write_point:
            for i in range(0,10):
                time_step_info = TimeStepInformation(i+1, 96)
                rt_dict_res = service.real_time_dispatch(da_dict_res, 
                                            datetime(2024,1,1),
                                            time_step_info, 
                                            TEST_ID, 
                                            self.energy_system)
                print('--- rt_dict_res: ', rt_dict_res['buy_nrt_bsp'])
            write_point.assert_called_with(TEST_ID, "buy_nrt_bsp", datetime(2024, 1, 1), rt_dict_res["buy_nrt_bsp"]) #loading_dual

if __name__ == '__main__':
    unittest.main()
