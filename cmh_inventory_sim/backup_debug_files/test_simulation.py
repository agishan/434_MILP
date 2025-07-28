import pandas as pd
import numpy as np
from pathlib import Path
import yaml
import logging
from typing import Dict, List, Any
import time
import sys
import os

# Add the parent directory to Python path to allow imports
script_dir = Path(__file__).parent
project_root = script_dir
sys.path.insert(0, str(project_root))

from cmh_inventory_sim.load_data import load_data
from cmh_inventory_sim.policies.eoq_policy import EOQPolicy
from cmh_inventory_sim.models.mip_model import MIPModel
from cmh_inventory_sim.simulation.engine_quiet import SimulationEngineQuiet
from scenarios.scenario_manager import ScenarioManager

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def create_test_data(sku_df: pd.DataFrame, demand_df: pd.DataFrame, 
                    num_items: int = 10, num_days: int = 30) -> tuple:
    """Create a smaller test dataset for faster testing."""
    print(f"\nCreating test dataset:")
    print(f"   - Items: {num_items}")
    print(f"   - Days: {num_days}")
    
    # Select top items by total demand
    item_demand_totals = demand_df.groupby('item_id')['demand'].sum().sort_values(ascending=False)
    top_items = item_demand_totals.head(num_items).index.tolist()
    
    # Filter SKU data
    test_sku_df = sku_df[sku_df['item_id'].isin(top_items)].copy()
    
    # Filter demand data
    test_demand_df = demand_df[
        (demand_df['item_id'].isin(top_items)) & 
        (demand_df['period'] <= num_days)
    ].copy()
    
    print(f"   - Selected items: {list(top_items)}")
    print(f"   - Test SKUs: {len(test_sku_df)}")
    print(f"   - Test demand records: {len(test_demand_df)}")
    
    return test_sku_df, test_demand_df

def run_test_simulation(policy_name: str, policy_instance: Any, 
                       sku_df: pd.DataFrame, demand_df: pd.DataFrame, 
                       config: dict, scenario_id: str) -> Dict:
    """Run a test simulation and return results."""
    print(f"\n{'='*50}")
    print(f"Running {policy_name} for scenario {scenario_id}")
    print(f"{'='*50}")
    
    logger.info(f"Running {policy_name} for scenario {scenario_id}")
    
    start_time = time.time()
    
    # Create simulation engine
    print(f"\nCreating simulation engine...")
    engine = SimulationEngineQuiet(sku_df, demand_df, config, policy_instance)
    
    # Run simulation
    print(f"\nStarting simulation...")
    sim_results = engine.run(num_days=len(demand_df['period'].unique()))
    
    # Save detailed logs
    log_dir = Path("sim_logs")
    log_dir.mkdir(exist_ok=True)
    log_file = log_dir / f"TEST_{policy_name}_{scenario_id}.parquet"
    sim_results.to_parquet(log_file)
    print(f"\nSaved detailed results to: {log_file}")
    
    # Calculate basic KPIs
    total_days = len(sim_results)
    total_cost = (sim_results['purchasing_cost'].sum() + 
                  sim_results['ordering_cost'].sum() + 
                  sim_results['holding_cost'].sum() + 
                  sim_results['transport_cost'].sum() + 
                  sim_results['waste_cost'].sum())
    
    runtime = time.time() - start_time
    
    result = {
        'policy': policy_name,
        'scenario': scenario_id,
        'runtime': runtime,
        'total_cost': total_cost,
        'total_days': total_days,
        'total_orders': sim_results['orders_placed'].sum(),
        'total_stockouts': sim_results['stockouts'].sum()
    }
    
    print(f"\n{policy_name} test simulation complete!")
    print(f"   - Total cost: ${total_cost:,.2f}")
    print(f"   - Runtime: {runtime:.2f}s")
    print(f"   - Total orders: {result['total_orders']}")
    print(f"   - Total stockouts: {result['total_stockouts']}")
    
    return result

def main():
    """Main execution function for test simulation."""
    print(f"\nCMH Inventory Simulation - TEST VERSION")
    print(f"{'='*60}")
    
    # Test parameters
    NUM_TEST_ITEMS = 5  # Only 5 items for quick testing
    NUM_TEST_DAYS = 10  # Only 10 days for quick testing
    
    # Load configuration
    print(f"\nLoading configuration...")
    with open('config.yaml', 'r') as f:
        base_config = yaml.safe_load(f)
    
    print(f"   - MIP horizon: {base_config['mip_horizon']} periods")
    print(f"   - MIP time limit: {base_config['mip_time_limit']} seconds")
    print(f"   - Lead time: {base_config['lead_time_days']} days")
    
    # Load full data
    print(f"\nLoading full dataset...")
    sku_df, demand_df, J, items = load_data()
    logger.info(f"Loaded {len(items)} items with {J} periods")
    
    print(f"   - Full SKUs: {len(sku_df)}")
    print(f"   - Full demand periods: {J}")
    print(f"   - Full demand records: {len(demand_df)}")
    
    # Create test dataset
    test_sku_df, test_demand_df = create_test_data(sku_df, demand_df, NUM_TEST_ITEMS, NUM_TEST_DAYS)
    
    # Initialize scenario manager
    print(f"\nInitializing scenario manager...")
    scenario_manager = ScenarioManager(base_config)
    scenario_ids = scenario_manager.get_all_scenario_ids()
    print(f"   - Scenarios to run: {len(scenario_ids)}")
    for scenario_id in scenario_ids:
        print(f"      - {scenario_id}")
    
    # Results storage
    all_results = []
    
    # Run test scenarios (only first 2 scenarios for testing)
    test_scenarios = scenario_ids[:2]  # Only test first 2 scenarios
    print(f"\nRunning test scenarios: {test_scenarios}")
    
    for scenario_id in test_scenarios:
        print(f"\nScenario: {scenario_id}")
        
        # Get scenario-specific configuration
        config = scenario_manager.get_scenario_config(scenario_id)
        scenario_demand_df = scenario_manager.apply_demand_modifier(scenario_id, test_demand_df)
        
        print(f"   - Demand modifier applied: {scenario_id}")
        print(f"   - Modified demand records: {len(scenario_demand_df)}")
        
        # Run EOQ policy
        print(f"\nRunning EOQ Policy")
        eoq_policy = EOQPolicy(test_sku_df, scenario_demand_df, config)
        eoq_results = run_test_simulation('EOQ', eoq_policy, test_sku_df, 
                                        scenario_demand_df, config, scenario_id)
        all_results.append(eoq_results)
        
        # Run MIP policy (with shorter time limit for testing)
        print(f"\nRunning MIP Policy")
        test_config = config.copy()
        test_config['mip_time_limit'] = 60  # 1 minute limit for testing
        mip_model = MIPModel(test_config)
        mip_results = run_test_simulation('MIP', mip_model, test_sku_df, 
                                        scenario_demand_df, config, scenario_id)
        all_results.append(mip_results)
    
    # Save summary results
    print(f"\nSaving test results...")
    results_df = pd.DataFrame(all_results)
    results_dir = Path("results")
    results_dir.mkdir(exist_ok=True)
    results_file = results_dir / "test_kpi_table.csv"
    results_df.to_csv(results_file, index=False)
    print(f"   - Test results saved to: {results_file}")
    
    # Print final summary
    print(f"\nTest simulation complete!")
    print(f"{'='*60}")
    
    # Summary by policy
    print(f"\nTest Results Summary by Policy:")
    policy_summary = results_df.groupby('policy').agg({
        'total_cost': ['mean', 'std'],
        'runtime': 'mean',
        'total_stockouts': 'sum',
        'total_orders': 'sum'
    }).round(2)
    
    print(policy_summary)
    
    # Best performing policy per scenario
    print(f"\nBest Policy per Test Scenario:")
    for scenario_id in test_scenarios:
        scenario_results = results_df[results_df['scenario'] == scenario_id]
        if len(scenario_results) > 0:
            best_policy = scenario_results.loc[scenario_results['total_cost'].idxmin()]
            print(f"   - {scenario_id}: {best_policy['policy']} (${best_policy['total_cost']:,.2f})")
    
    # Overall best policy
    if len(results_df) > 0:
        overall_best = results_df.loc[results_df['total_cost'].idxmin()]
        print(f"\nOverall Best Performance:")
        print(f"   - Policy: {overall_best['policy']}")
        print(f"   - Scenario: {overall_best['scenario']}")
        print(f"   - Total Cost: ${overall_best['total_cost']:,.2f}")
        print(f"   - Runtime: {overall_best['runtime']:.2f}s")
    
    logger.info("Test simulation complete!")
    
    return results_df

if __name__ == "__main__":
    main() 