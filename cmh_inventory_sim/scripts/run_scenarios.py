import pandas as pd
import numpy as np
from pathlib import Path
import yaml
import logging
from typing import Dict, List, Any
import time
import sys
import os
import argparse

# Add the parent directory to Python path to allow imports
script_dir = Path(__file__).parent
project_root = script_dir.parent
sys.path.insert(0, str(project_root))

from cmh_inventory_sim.load_data import load_data
from cmh_inventory_sim.policies.eoq_policy import EOQPolicy
from cmh_inventory_sim.models.mip_model import MIPModel
from cmh_inventory_sim.simulation.engine import SimulationEngine
from scenarios.scenario_manager import ScenarioManager

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def calculate_kpis(sim_results: pd.DataFrame) -> Dict[str, float]:
    """Calculate KPIs from simulation results."""
    total_days = len(sim_results)
    
    print(f"\nCalculating KPIs from {total_days} days of simulation...")
    
    # Sum all cost components
    purchasing_cost = sim_results['purchasing_cost'].sum()
    ordering_cost = sim_results['ordering_cost'].sum()
    holding_cost = sim_results['holding_cost'].sum()
    transport_cost = sim_results['transport_cost'].sum()
    waste_cost = sim_results['waste_cost'].sum()
    
    total_cost = purchasing_cost + ordering_cost + holding_cost + transport_cost + waste_cost
    
    # Calculate KPIs
    kpis = {
        'total_cost': total_cost,
        'purchasing_cost': purchasing_cost,
        'ordering_cost': ordering_cost,
        'holding_cost': holding_cost,
        'transport_cost': transport_cost,
        'waste_cost': waste_cost,
        'holding_cost_share': (holding_cost / total_cost * 100) if total_cost > 0 else 0,
        'pos_per_year': sim_results['orders_placed'].sum() / (total_days / 365),
        'avg_pallet_utilization': np.mean([u for day_utils in sim_results['pallet_utilization'] 
                                          for u in day_utils if day_utils]),
        'peak_inventory_value': sim_results['on_hand_value'].max(),
        'avg_inventory_value': sim_results['on_hand_value'].mean(),
        'total_stockouts': sim_results['stockouts'].sum(),
        'avg_daily_cost': total_cost / total_days
    }
    
    print(f"   Cost Breakdown:")
    print(f"      - Purchasing: ${purchasing_cost:,.2f} ({purchasing_cost/total_cost*100:.1f}%)")
    print(f"      - Ordering: ${ordering_cost:,.2f} ({ordering_cost/total_cost*100:.1f}%)")
    print(f"      - Holding: ${holding_cost:,.2f} ({holding_cost/total_cost*100:.1f}%)")
    print(f"      - Transport: ${transport_cost:,.2f} ({transport_cost/total_cost*100:.1f}%)")
    print(f"      - Waste: ${waste_cost:,.2f} ({waste_cost/total_cost*100:.1f}%)")
    print(f"      - TOTAL: ${total_cost:,.2f}")
    
    print(f"   Performance Metrics:")
    print(f"      - Orders per year: {kpis['pos_per_year']:.1f}")
    print(f"      - Avg pallet utilization: {kpis['avg_pallet_utilization']:.1f}%")
    print(f"      - Peak inventory value: ${kpis['peak_inventory_value']:,.0f}")
    print(f"      - Avg inventory value: ${kpis['avg_inventory_value']:,.0f}")
    print(f"      - Total stockouts: {kpis['total_stockouts']}")
    print(f"      - Avg daily cost: ${kpis['avg_daily_cost']:.2f}")
    
    return kpis

def run_single_simulation(policy_name: str, policy_instance: Any, 
                         sku_df: pd.DataFrame, demand_df: pd.DataFrame, 
                         config: dict, scenario_id: str) -> Dict:
    """Run a single simulation and return results."""
    print(f"\n{'='*60}")
    print(f"Running {policy_name} for scenario {scenario_id}")
    print(f"{'='*60}")
    
    logger.info(f"Running {policy_name} for scenario {scenario_id}")
    
    start_time = time.time()
    
    # Create simulation engine
    print(f"\nCreating simulation engine...")
    engine = SimulationEngine(sku_df, demand_df, config, policy_instance)
    
    # Run simulation
    print(f"\nStarting simulation...")
    sim_results = engine.run(num_days=len(demand_df['period'].unique()))
    
    # Save detailed logs
    log_dir = Path("sim_logs")
    log_dir.mkdir(exist_ok=True)
    log_file = log_dir / f"{policy_name}_{scenario_id}.parquet"
    sim_results.to_parquet(log_file)
    print(f"\nSaved detailed results to: {log_file}")
    
    # Calculate KPIs
    kpis = calculate_kpis(sim_results)
    
    runtime = time.time() - start_time
    print(f"\nSimulation runtime: {runtime:.2f} seconds")
    
    result = {
        'policy': policy_name,
        'scenario': scenario_id,
        'runtime': runtime,
        **kpis
    }
    
    print(f"\n{policy_name} simulation complete!")
    print(f"   - Total cost: ${kpis['total_cost']:,.2f}")
    print(f"   - Runtime: {runtime:.2f}s")
    
    return result

def main():
    """Main execution function."""
    # Parse command line arguments
    parser = argparse.ArgumentParser(description='Run CMH Inventory Simulation Scenarios')
    parser.add_argument('--mip-only', action='store_true', 
                       help='Run only MIP scenarios (skip EOQ)')
    parser.add_argument('--eoq-only', action='store_true', 
                       help='Run only EOQ scenarios (skip MIP)')
    parser.add_argument('--scenarios', nargs='+', 
                       help='Specific scenarios to run (e.g., A_base B_low_holding)')
    args = parser.parse_args()
    
    print(f"\nCMH Inventory Simulation - Multi-Scenario Analysis")
    print(f"{'='*60}")
    
    # Determine which policies to run
    run_eoq = not args.mip_only
    run_mip = not args.eoq_only
    
    if args.mip_only:
        print(f"Running MIP scenarios only")
    elif args.eoq_only:
        print(f"Running EOQ scenarios only")
    else:
        print(f"Running both EOQ and MIP scenarios")
    
    # Load configuration
    print(f"\nLoading configuration...")
    with open('config.yaml', 'r') as f:
        base_config = yaml.safe_load(f)
    
    print(f"   - MIP horizon: {base_config['mip_horizon']} periods")
    print(f"   - MIP time limit: {base_config['mip_time_limit']} seconds")
    print(f"   - MIP gap tolerance: {base_config['mip_gap']}")
    print(f"   - Lead time: {base_config['lead_time_days']} days")
    print(f"   - Expiry days: {base_config['expiry_days']} days")
    
    # Load data
    print(f"\nLoading data...")
    sku_df, demand_df, J, items = load_data()
    logger.info(f"Loaded {len(items)} items with {J} periods")
    
    print(f"   - SKUs loaded: {len(sku_df)}")
    print(f"   - Demand periods: {J}")
    print(f"   - Total demand records: {len(demand_df)}")
    print(f"   - Avg demand per period: {len(demand_df)/J:.1f} items")
    
    # Initialize scenario manager
    print(f"\nInitializing scenario manager...")
    scenario_manager = ScenarioManager(base_config)
    all_scenario_ids = scenario_manager.get_all_scenario_ids()
    
    # Filter scenarios if specific ones requested
    if args.scenarios:
        scenario_ids = [s for s in args.scenarios if s in all_scenario_ids]
        if not scenario_ids:
            print(f"Error: No valid scenarios found in {args.scenarios}")
            return
        print(f"   - Running specific scenarios: {len(scenario_ids)}")
    else:
        scenario_ids = all_scenario_ids
        print(f"   - Running all scenarios: {len(scenario_ids)}")
    
    for scenario_id in scenario_ids:
        print(f"      - {scenario_id}")
    
    # Results storage
    all_results = []
    
    # Calculate total simulations
    policies_per_scenario = 0
    if run_eoq:
        policies_per_scenario += 1
    if run_mip:
        policies_per_scenario += 1
    
    total_simulations = len(scenario_ids) * policies_per_scenario
    current_simulation = 0
    
    print(f"\nStarting {total_simulations} simulations...")
    
    for scenario_id in scenario_ids:
        print(f"\nScenario: {scenario_id}")
        
        # Get scenario-specific configuration
        config = scenario_manager.get_scenario_config(scenario_id)
        scenario_demand_df = scenario_manager.apply_demand_modifier(scenario_id, demand_df)
        
        print(f"   - Demand modifier applied: {scenario_id}")
        print(f"   - Modified demand records: {len(scenario_demand_df)}")
        
        # Run EOQ policy if requested
        if run_eoq:
            current_simulation += 1
            print(f"\nRunning EOQ Policy (simulation {current_simulation}/{total_simulations})")
            eoq_policy = EOQPolicy(sku_df, scenario_demand_df, config)
            eoq_results = run_single_simulation('EOQ', eoq_policy, sku_df, 
                                              scenario_demand_df, config, scenario_id)
            all_results.append(eoq_results)
        
        # Run MIP policy if requested
        if run_mip:
            current_simulation += 1
            print(f"\nRunning MIP Policy (simulation {current_simulation}/{total_simulations})")
            mip_model = MIPModel(config)
            mip_results = run_single_simulation('MIP', mip_model, sku_df, 
                                              scenario_demand_df, config, scenario_id)
            all_results.append(mip_results)
    
    # Save summary results
    print(f"\nSaving summary results...")
    results_df = pd.DataFrame(all_results)
    results_dir = Path("results")
    results_dir.mkdir(exist_ok=True)
    results_file = results_dir / "kpi_table.csv"
    results_df.to_csv(results_file, index=False)
    print(f"   - Results saved to: {results_file}")
    
    # Print final summary
    print(f"\nAll simulations complete!")
    print(f"{'='*60}")
    
    # Summary by policy (only if multiple policies were run)
    if run_eoq and run_mip:
        print(f"\nResults Summary by Policy:")
        policy_summary = results_df.groupby('policy').agg({
            'total_cost': ['mean', 'std'],
            'runtime': 'mean',
            'total_stockouts': 'sum',
            'pos_per_year': 'mean'
        }).round(2)
        
        print(policy_summary)
        
        # Best performing policy per scenario
        print(f"\nBest Policy per Scenario:")
        for scenario_id in scenario_ids:
            scenario_results = results_df[results_df['scenario'] == scenario_id]
            if len(scenario_results) > 1:  # Only compare if multiple policies
                best_policy = scenario_results.loc[scenario_results['total_cost'].idxmin()]
                print(f"   - {scenario_id}: {best_policy['policy']} (${best_policy['total_cost']:,.2f})")
            else:
                policy = scenario_results.iloc[0]
                print(f"   - {scenario_id}: {policy['policy']} (${policy['total_cost']:,.2f})")
        
        # Overall best policy
        overall_best = results_df.loc[results_df['total_cost'].idxmin()]
        print(f"\nOverall Best Performance:")
        print(f"   - Policy: {overall_best['policy']}")
        print(f"   - Scenario: {overall_best['scenario']}")
        print(f"   - Total Cost: ${overall_best['total_cost']:,.2f}")
        print(f"   - Runtime: {overall_best['runtime']:.2f}s")
    else:
        # Single policy summary
        policy_name = "MIP" if run_mip else "EOQ"
        print(f"\nResults Summary for {policy_name} Policy:")
        policy_summary = results_df.groupby('scenario').agg({
            'total_cost': 'first',
            'runtime': 'first',
            'total_stockouts': 'first',
            'pos_per_year': 'first'
        }).round(2)
        
        print(policy_summary)
        
        # Best scenario
        best_scenario = results_df.loc[results_df['total_cost'].idxmin()]
        print(f"\nBest {policy_name} Scenario:")
        print(f"   - Scenario: {best_scenario['scenario']}")
        print(f"   - Total Cost: ${best_scenario['total_cost']:,.2f}")
        print(f"   - Runtime: {best_scenario['runtime']:.2f}s")
    
    logger.info("Simulation complete!")
    
    return results_df

if __name__ == "__main__":
    main()