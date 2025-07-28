import copy
import numpy as np
import pandas as pd
from typing import Dict, Any, List

class ScenarioManager:
    def __init__(self, base_config: dict):
        self.base_config = base_config
        self.scenarios = self._define_scenarios()
    
    def _define_scenarios(self) -> Dict[str, Dict[str, Any]]:
        """Define scenarios focused on MIP vs EOQ comparison drivers."""
        scenarios = {
            # Base case
            'A_base': {
                'description': 'Base scenario',
                'config_changes': {},
                'demand_modifier': None
            },
            
            # Holding cost sensitivity (key EOQ driver)
            'B_low_holding': {
                'description': 'Low holding cost - favors larger orders',
                'config_changes': {'holding_cost_rate': 0.10},
                'demand_modifier': None
            },
            'B_high_holding': {
                'description': 'High holding cost - favors smaller orders', 
                'config_changes': {'holding_cost_rate': 0.40},
                'demand_modifier': None
            },
            
            # Transportation cost sensitivity (key MIP advantage driver)
            'C_low_transport': {
                'description': 'Low transport cost - reduces coordination benefit',
                'config_changes': {'transport_cost_T': 50},
                'demand_modifier': None
            },
            'C_high_transport': {
                'description': 'High transport cost - increases coordination benefit',
                'config_changes': {'transport_cost_T': 500},
                'demand_modifier': None
            },
            'C_no_transport': {
                'description': 'No transport cost - pure lot sizing comparison',
                'config_changes': {'transport_cost_T': 0},
                'demand_modifier': None
            },
            
            # Ordering cost sensitivity 
            'D_low_ordering': {
                'description': 'Low ordering cost - favors frequent orders',
                'config_changes': {'ordering_cost_F': 5},
                'demand_modifier': None
            },
            'D_high_ordering': {
                'description': 'High ordering cost - favors infrequent orders',
                'config_changes': {'ordering_cost_F': 50},
                'demand_modifier': None
            },
            
            # Capacity constraint tightness (key MIP constraint)
            'E_tight_capacity': {
                'description': 'Tight pallet capacity - forces coordination',
                'config_changes': {'pallet_capacity_U': 90000},  # 10% smaller
                'demand_modifier': None
            },
            'E_loose_capacity': {
                'description': 'Very loose capacity - minimal constraint',
                'config_changes': {'pallet_capacity_U': 10000000},  # 10x larger
                'demand_modifier': None
            },
            
            # Combined extreme scenarios
            'F_coordination_favored': {
                'description': 'High transport + tight capacity - MIP should dominate',
                'config_changes': {
                    'transport_cost_T': 800,
                    'pallet_capacity_U': 1000000,
                    'holding_cost_rate': 0.15
                },
                'demand_modifier': None
            },
            'G_eoq_favored': {
                'description': 'No transport + loose capacity - EOQ should be competitive',
                'config_changes': {
                    'transport_cost_T': 0,
                    'pallet_capacity_U': 50000000,
                    'ordering_cost_F': 5,
                    'holding_cost_rate': 0.35
                },
                'demand_modifier': None
            },
            
            # MIP horizon sensitivity
            'H_short_horizon': {
                'description': 'Short planning horizon - limits optimization',
                'config_changes': {'mip_horizon': 7},
                'demand_modifier': None
            },
            'H_long_horizon': {
                'description': 'Long planning horizon - more optimization opportunity',
                'config_changes': {'mip_horizon': 28},
                'demand_modifier': None
            }
        }
        return scenarios
    
    def get_scenario_config(self, scenario_id: str) -> Dict[str, Any]:
        """Get configuration for a specific scenario."""
        if scenario_id not in self.scenarios:
            raise ValueError(f"Unknown scenario: {scenario_id}")
        
        scenario = self.scenarios[scenario_id]
        config = copy.deepcopy(self.base_config)
        config.update(scenario['config_changes'])
        
        return config
    
    def apply_demand_modifier(self, scenario_id: str, demand_df: pd.DataFrame) -> pd.DataFrame:
        """Apply demand modifications for a scenario."""
        if scenario_id not in self.scenarios:
            raise ValueError(f"Unknown scenario: {scenario_id}")
        
        scenario = self.scenarios[scenario_id]
        if scenario['demand_modifier'] is not None:
            return scenario['demand_modifier'](demand_df)
        
        return demand_df.copy()
    
    def _create_demand_spike_modifier(self, demand_df: pd.DataFrame) -> pd.DataFrame:
        """Create a 30% demand spike in a random 7-day window."""
        modified_df = demand_df.copy()
        
        # Choose random starting day
        max_period = modified_df['period'].max()
        if max_period > 7:
            spike_start = np.random.randint(1, max_period - 6)
            spike_periods = list(range(spike_start, spike_start + 7))
            
            # Apply 30% increase
            mask = modified_df['period'].isin(spike_periods)
            modified_df.loc[mask, 'demand'] *= 1.3
        
        return modified_df
    
    def get_all_scenario_ids(self) -> List[str]:
        """Get list of all scenario IDs."""
        return list(self.scenarios.keys())