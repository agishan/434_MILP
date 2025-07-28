#!/usr/bin/env python3
"""
Master Analysis Script for CMH Inventory Simulation
Combines comprehensive EOQ vs MIP analysis with scenario analysis and detailed cost breakdowns.
"""

import sys
import argparse
import time
from pathlib import Path
import pandas as pd
import yaml
import numpy as np
from datetime import datetime

# Add the project root to the path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from cmh_inventory_sim.load_data import load_data
from cmh_inventory_sim.simulation.engine import SimulationEngine
from cmh_inventory_sim.policies.eoq_policy import EOQPolicy
from cmh_inventory_sim.policies.mip_policy import MIPPolicy
from scenarios.scenario_manager import ScenarioManager

def load_data_last_month(data_dir: Path = Path("data")) -> tuple:
    """
    Load all SKU data and only the last month of demand data.
    
    Returns:
        sku_df: DataFrame with all SKU information
        demand_df: DataFrame with only last month of demand data
        J: Number of periods (last month)
        items: List of all unique item IDs
    """
    print(f"\nLoading data from: {data_dir}")
    
    # Load SKU data (all SKUs)
    print(f"\nLoading SKU data...")
    sku_file = data_dir / "sku_data.csv"
    if not sku_file.exists():
        raise FileNotFoundError(f"SKU data file not found: {sku_file}")
    
    sku_df = pd.read_csv(sku_file)
    print(f"   - Loaded {len(sku_df)} SKU records")
    print(f"   - Columns: {list(sku_df.columns)}")
    
    # Validate SKU data
    print(f"\nValidating SKU data...")
    if not sku_df['item_id'].is_unique:
        duplicates = sku_df[sku_df['item_id'].duplicated()]['item_id'].unique()
        raise ValueError(f"Duplicate item_id values found: {duplicates}")
    print(f"   - All item_id values are unique")
    
    # Filter out items with zero or negative values
    original_count = len(sku_df)
    print(f"\nFiltering SKU data...")
    print(f"   - Original SKUs: {original_count}")
    
    sku_df = sku_df[
        (sku_df['purchasing_price'] > 0) & 
        (sku_df['holding_cost'] > 0) & 
        (sku_df['volume'] > 0)
    ].copy()
    
    filtered_count = len(sku_df)
    if filtered_count < original_count:
        print(f"   - Filtered out {original_count - filtered_count} problematic SKUs")
        print(f"   - Remaining SKUs: {filtered_count}")
    else:
        print(f"   - All SKUs passed validation")
    
    # Load demand data
    print(f"\nLoading demand data...")
    demand_file = data_dir / "demand_data.csv"
    if not demand_file.exists():
        raise FileNotFoundError(f"Demand data file not found: {demand_file}")
    
    demand_df = pd.read_csv(demand_file)
    print(f"   - Loaded {len(demand_df)} demand records")
    print(f"   - Columns: {list(demand_df.columns)}")
    
    # Show demand data summary
    periods = demand_df['period'].unique()
    print(f"   - Periods: {periods.min()} - {periods.max()} (total: {len(periods)})")
    print(f"   - Demand range: {demand_df['demand'].min():.2f} - {demand_df['demand'].max():.2f}")
    print(f"   - Total demand: {demand_df['demand'].sum():.2f} units")
    
    # Filter to last month (last 30 periods)
    last_month_start = periods.max() - 29  # Last 30 periods
    demand_df = demand_df[demand_df['period'] >= last_month_start].copy()
    
    print(f"\nFiltering to last month of data...")
    print(f"   - Last month periods: {last_month_start} - {periods.max()}")
    print(f"   - Last month demand records: {len(demand_df)}")
    print(f"   - Last month total demand: {demand_df['demand'].sum():.2f} units")
    
    # Validate demand data
    print(f"\nValidating demand data...")
    missing_items = set(demand_df['item_id']) - set(sku_df['item_id'])
    if missing_items:
        print(f"   - Items in demand data not found in SKU data: {missing_items}")
        raise ValueError(f"Items {missing_items} in demand_data not found in sku_data")
    else:
        print(f"   - All demand items found in SKU data")
    
    # Check for items in SKU data but not in demand data
    missing_demand = set(sku_df['item_id']) - set(demand_df['item_id'])
    if missing_demand:
        print(f"   - {len(missing_demand)} SKUs have no demand data in last month (will be filled with zeros)")
    
    # Fill missing periods with zero demand
    items = list(sku_df['item_id'].unique())
    J = demand_df['period'].max()
    
    print(f"\nProcessing demand data...")
    print(f"   - Unique items: {len(items)}")
    print(f"   - Total periods: {J}")
    print(f"   - Expected total records: {len(items) * J}")
    
    # Create complete index
    full_index = pd.MultiIndex.from_product(
        [items, range(last_month_start, J + 1)], 
        names=['item_id', 'period']
    )
    
    # Reindex and fill missing values
    demand_df = demand_df.set_index(['item_id', 'period']).reindex(full_index, fill_value=0)
    demand_df = demand_df.reset_index()
    demand_df['demand'] = demand_df.get('demand', 0).fillna(0)
    
    # Remap periods to start from 1 for simulation
    period_mapping = {old_period: new_period for new_period, old_period in enumerate(range(last_month_start, J + 1), 1)}
    demand_df['period'] = demand_df['period'].map(period_mapping)
    
    print(f"   - Final demand records: {len(demand_df)}")
    print(f"   - Non-zero demand records: {len(demand_df[demand_df['demand'] > 0])}")
    print(f"   - Zero demand records: {len(demand_df[demand_df['demand'] == 0])}")
    
    # Final summary
    print(f"\nData loading complete!")
    print(f"   - SKUs: {len(sku_df)}")
    print(f"   - Periods: {J}")
    print(f"   - Demand records: {len(demand_df)}")
    print(f"   - Total demand volume: {demand_df['demand'].sum():.2f} units")
    print(f"   - Average demand per period: {demand_df['demand'].sum() / J:.2f} units")
    
    return sku_df, demand_df, J, items

def calculate_detailed_costs(sim_results: pd.DataFrame) -> dict:
    """Calculate detailed cost breakdown from simulation results."""
    total_days = len(sim_results)
    
    # Sum all cost components
    purchasing_cost = sim_results['purchasing_cost'].sum()
    ordering_cost = sim_results['ordering_cost'].sum()
    holding_cost = sim_results['holding_cost'].sum()
    transport_cost = sim_results['transport_cost'].sum()
    waste_cost = sim_results['waste_cost'].sum()
    
    total_cost = purchasing_cost + ordering_cost + holding_cost + transport_cost + waste_cost
    
    # Calculate detailed metrics
    detailed_costs = {
        'total_cost': total_cost,
        'purchasing_cost': purchasing_cost,
        'ordering_cost': ordering_cost,
        'holding_cost': holding_cost,
        'transport_cost': transport_cost,
        'waste_cost': waste_cost,
        'purchasing_cost_pct': (purchasing_cost / total_cost * 100) if total_cost > 0 else 0,
        'ordering_cost_pct': (ordering_cost / total_cost * 100) if total_cost > 0 else 0,
        'holding_cost_pct': (holding_cost / total_cost * 100) if total_cost > 0 else 0,
        'transport_cost_pct': (transport_cost / total_cost * 100) if total_cost > 0 else 0,
        'waste_cost_pct': (waste_cost / total_cost * 100) if total_cost > 0 else 0,
        'avg_daily_cost': total_cost / total_days,
        'total_orders': sim_results['orders_placed'].sum(),
        'total_stockouts': sim_results['stockouts'].sum(),
        'peak_inventory_value': sim_results['on_hand_value'].max(),
        'avg_inventory_value': sim_results['on_hand_value'].mean(),
        'orders_per_year': sim_results['orders_placed'].sum() / (total_days / 365),
        'avg_pallet_utilization': np.mean([u for day_utils in sim_results['pallet_utilization'] 
                                          for u in day_utils if day_utils]) if any(sim_results['pallet_utilization']) else 0
    }
    
    return detailed_costs

def run_policy_analysis(policy_name: str, policy_class, sku_df: pd.DataFrame, 
                       demand_df: pd.DataFrame, config: dict, days: int, scenario_id: str = "base") -> dict:
    """
    Run analysis for a specific policy.
    
    Args:
        policy_name: Name of the policy (EOQ or MIP)
        policy_class: Policy class to instantiate
        sku_df: SKU data
        demand_df: Demand data
        config: Configuration
        days: Number of simulation days
        scenario_id: Scenario identifier
        
    Returns:
        Dictionary with results
    """
    print(f"\n{'='*80}")
    print(f"RUNNING {policy_name.upper()} POLICY ANALYSIS - SCENARIO: {scenario_id.upper()}")
    print(f"{'='*80}")
    
    start_time = time.time()
    
    try:
        # Initialize policy
        print(f"\nInitializing {policy_name} policy...")
        policy = policy_class(sku_df, demand_df, config)
        
        # Initialize simulation engine
        print(f"\nInitializing simulation engine...")
        engine = SimulationEngine(sku_df, demand_df, config, policy)
        
        # Run simulation
        print(f"\nRunning {policy_name} simulation for {days} days...")
        results = engine.run(days)
        
        # Calculate detailed costs
        detailed_costs = calculate_detailed_costs(results)
        
        runtime = time.time() - start_time
        
        # Compile results
        policy_results = {
            'policy': policy_name,
            'scenario': scenario_id,
            'total_cost': detailed_costs['total_cost'],
            'purchasing_cost': detailed_costs['purchasing_cost'],
            'ordering_cost': detailed_costs['ordering_cost'],
            'holding_cost': detailed_costs['holding_cost'],
            'transport_cost': detailed_costs['transport_cost'],
            'waste_cost': detailed_costs['waste_cost'],
            'purchasing_cost_pct': detailed_costs['purchasing_cost_pct'],
            'ordering_cost_pct': detailed_costs['ordering_cost_pct'],
            'holding_cost_pct': detailed_costs['holding_cost_pct'],
            'transport_cost_pct': detailed_costs['transport_cost_pct'],
            'waste_cost_pct': detailed_costs['waste_cost_pct'],
            'average_daily_cost': detailed_costs['avg_daily_cost'],
            'total_orders': detailed_costs['total_orders'],
            'total_stockouts': detailed_costs['total_stockouts'],
            'peak_inventory_value': detailed_costs['peak_inventory_value'],
            'average_inventory_value': detailed_costs['avg_inventory_value'],
            'orders_per_year': detailed_costs['orders_per_year'],
            'avg_pallet_utilization': detailed_costs['avg_pallet_utilization'],
            'runtime_seconds': runtime,
            'simulation_days': days,
            'skus_processed': len(sku_df)
        }
        
        print(f"\n{policy_name} Analysis Complete!")
        print(f"   - Total cost: ${detailed_costs['total_cost']:,.2f}")
        print(f"   - Average daily cost: ${detailed_costs['avg_daily_cost']:,.2f}")
        print(f"   - Total orders: {detailed_costs['total_orders']}")
        print(f"   - Total stockouts: {detailed_costs['total_stockouts']}")
        print(f"   - Runtime: {runtime:.2f} seconds")
        
        # Print detailed cost breakdown
        print(f"\nDetailed Cost Breakdown:")
        print(f"   - Purchasing: ${detailed_costs['purchasing_cost']:,.2f} ({detailed_costs['purchasing_cost_pct']:.1f}%)")
        print(f"   - Ordering: ${detailed_costs['ordering_cost']:,.2f} ({detailed_costs['ordering_cost_pct']:.1f}%)")
        print(f"   - Holding: ${detailed_costs['holding_cost']:,.2f} ({detailed_costs['holding_cost_pct']:.1f}%)")
        print(f"   - Transport: ${detailed_costs['transport_cost']:,.2f} ({detailed_costs['transport_cost_pct']:.1f}%)")
        print(f"   - Waste: ${detailed_costs['waste_cost']:,.2f} ({detailed_costs['waste_cost_pct']:.1f}%)")
        
        return policy_results
        
    except Exception as e:
        print(f"\n{policy_name} analysis failed: {e}")
        runtime = time.time() - start_time
        return {
            'policy': policy_name,
            'scenario': scenario_id,
            'total_cost': float('inf'),
            'purchasing_cost': 0,
            'ordering_cost': 0,
            'holding_cost': 0,
            'transport_cost': 0,
            'waste_cost': 0,
            'purchasing_cost_pct': 0,
            'ordering_cost_pct': 0,
            'holding_cost_pct': 0,
            'transport_cost_pct': 0,
            'waste_cost_pct': 0,
            'average_daily_cost': float('inf'),
            'total_orders': 0,
            'total_stockouts': 0,
            'peak_inventory_value': 0,
            'average_inventory_value': 0,
            'orders_per_year': 0,
            'avg_pallet_utilization': 0,
            'runtime_seconds': runtime,
            'simulation_days': days,
            'skus_processed': len(sku_df),
            'error': str(e)
        }

def run_scenario_analysis(sku_df: pd.DataFrame, demand_df: pd.DataFrame, base_config: dict, days: int) -> list:
    """Run analysis across all scenarios."""
    print(f"\n{'='*80}")
    print(f"RUNNING SCENARIO ANALYSIS")
    print(f"{'='*80}")
    
    # Initialize scenario manager
    scenario_manager = ScenarioManager(base_config)
    scenario_ids = scenario_manager.get_all_scenario_ids()
    
    print(f"\nScenarios to analyze: {scenario_ids}")
    
    all_results = []
    
    for scenario_id in scenario_ids:
        print(f"\n{'='*60}")
        print(f"ANALYZING SCENARIO: {scenario_id.upper()}")
        print(f"{'='*60}")
        
        # Get scenario-specific configuration
        config = scenario_manager.get_scenario_config(scenario_id)
        scenario_demand_df = scenario_manager.apply_demand_modifier(scenario_id, demand_df)
        
        print(f"   - Scenario: {scenario_id}")
        print(f"   - Description: {scenario_manager.scenarios[scenario_id]['description']}")
        print(f"   - Modified demand records: {len(scenario_demand_df)}")
        
        # Run EOQ policy
        eoq_results = run_policy_analysis('EOQ', EOQPolicy, sku_df, scenario_demand_df, config, days, scenario_id)
        all_results.append(eoq_results)
        
        # Run MIP policy
        mip_results = run_policy_analysis('MIP', MIPPolicy, sku_df, scenario_demand_df, config, days, scenario_id)
        all_results.append(mip_results)
    
    return all_results

def print_comprehensive_summary(results_df: pd.DataFrame):
    """Print comprehensive summary of all results."""
    print(f"\n{'='*80}")
    print(f"COMPREHENSIVE ANALYSIS SUMMARY")
    print(f"{'='*80}")
    
    # Group by scenario
    scenarios = results_df['scenario'].unique()
    
    for scenario in scenarios:
        scenario_results = results_df[results_df['scenario'] == scenario]
        
        print(f"\n{'='*60}")
        print(f"SCENARIO: {scenario.upper()}")
        print(f"{'='*60}")
        
        print(f"\nPolicy Comparison:")
        print(f"{'Policy':<8} {'Total Cost':<15} {'Daily Cost':<15} {'Orders':<8} {'Stockouts':<10} {'Runtime':<10}")
        print(f"{'-'*70}")
        
        for _, row in scenario_results.iterrows():
            cost_str = f"${row['total_cost']:,.0f}" if row['total_cost'] != float('inf') else "FAILED"
            daily_str = f"${row['average_daily_cost']:,.0f}" if row['average_daily_cost'] != float('inf') else "FAILED"
            runtime_str = f"{row['runtime_seconds']:.1f}s"
            
            print(f"{row['policy']:<8} {cost_str:<15} {daily_str:<15} {row['total_orders']:<8} {row['total_stockouts']:<10} {runtime_str:<10}")
        
        # Find best policy for this scenario
        valid_results = scenario_results[scenario_results['total_cost'] != float('inf')]
        if len(valid_results) > 0:
            best_policy = valid_results.loc[valid_results['total_cost'].idxmin()]
            print(f"\nBest Policy for {scenario}: {best_policy['policy']}")
            print(f"   - Total Cost: ${best_policy['total_cost']:,.2f}")
            print(f"   - Average Daily Cost: ${best_policy['average_daily_cost']:,.2f}")
        
        # Cost breakdown for this scenario
        print(f"\nDetailed Cost Breakdown for {scenario}:")
        for _, row in scenario_results.iterrows():
            if row['total_cost'] != float('inf'):
                print(f"\n{row['policy']} Policy:")
                print(f"   - Purchasing: ${row['purchasing_cost']:,.2f} ({row['purchasing_cost_pct']:.1f}%)")
                print(f"   - Ordering: ${row['ordering_cost']:,.2f} ({row['ordering_cost_pct']:.1f}%)")
                print(f"   - Holding: ${row['holding_cost']:,.2f} ({row['holding_cost_pct']:.1f}%)")
                print(f"   - Transport: ${row['transport_cost']:,.2f} ({row['transport_cost_pct']:.1f}%)")
                print(f"   - Waste: ${row['waste_cost']:,.2f} ({row['waste_cost_pct']:.1f}%)")

def main():
    parser = argparse.ArgumentParser(description='Master analysis script for CMH inventory simulation')
    parser.add_argument('--days', type=int, default=30,
                        help='Number of simulation days (default: 30)')
    parser.add_argument('--output', type=str, default='master_analysis_results.csv',
                        help='Output file for results (default: master_analysis_results.csv)')
    parser.add_argument('--analysis-type', choices=['comprehensive', 'scenarios', 'both'], default='both',
                        help='Type of analysis to run (default: both)')
    args = parser.parse_args()
    
    print("=" * 80)
    print("MASTER ANALYSIS: CMH Inventory Simulation")
    print("=" * 80)
    print(f"Analysis Type: {args.analysis_type.upper()}")
    print(f"Simulation Days: {args.days}")
    print(f"Output File: {args.output}")
    
    # Load configuration
    with open("config.yaml", 'r') as f:
        base_config = yaml.safe_load(f)
    
    print(f"\nConfiguration loaded:")
    print(f"   - Safety stock days: {base_config['safety_stock_days']}")
    print(f"   - Lead time: {base_config['lead_time_days']} days")
    print(f"   - MIP horizon: {base_config['mip_horizon']} periods")
    print(f"   - MIP time limit: {base_config['mip_time_limit']} seconds")
    
    # Load data
    print(f"\n{'='*80}")
    print("LOADING DATA (All SKUs, Last Month Only)")
    print(f"{'='*80}")
    
    sku_df, demand_df, J, items = load_data_last_month()
    
    all_results = []
    
    # Run comprehensive analysis (base scenario only)
    if args.analysis_type in ['comprehensive', 'both']:
        print(f"\n{'='*80}")
        print("RUNNING COMPREHENSIVE ANALYSIS (Base Scenario)")
        print(f"{'='*80}")
        
        eoq_results = run_policy_analysis('EOQ', EOQPolicy, sku_df, demand_df, base_config, args.days, 'A_base')
        all_results.append(eoq_results)
        
        mip_results = run_policy_analysis('MIP', MIPPolicy, sku_df, demand_df, base_config, args.days, 'A_base')
        all_results.append(mip_results)
    
    # Run scenario analysis
    if args.analysis_type in ['scenarios', 'both']:
        scenario_results = run_scenario_analysis(sku_df, demand_df, base_config, args.days)
        all_results.extend(scenario_results)
    
    # Save results
    results_df = pd.DataFrame(all_results)
    results_df.to_csv(args.output, index=False)
    print(f"\nResults saved to: {args.output}")
    
    # Print comprehensive summary
    print_comprehensive_summary(results_df)
    
    # Final summary
    print(f"\n{'='*80}")
    print("MASTER ANALYSIS COMPLETE")
    print(f"{'='*80}")
    print(f"   - Results file: {args.output}")
    print(f"   - SKUs analyzed: {len(sku_df)}")
    print(f"   - Simulation period: {args.days} days")
    print(f"   - Total analyses run: {len(all_results)}")
    print(f"   - Scenarios analyzed: {len(results_df['scenario'].unique())}")
    
    # Show best overall policy
    valid_results = results_df[results_df['total_cost'] != float('inf')]
    if len(valid_results) > 0:
        best_overall = valid_results.loc[valid_results['total_cost'].idxmin()]
        print(f"\nBest Overall Performance:")
        print(f"   - Policy: {best_overall['policy']}")
        print(f"   - Scenario: {best_overall['scenario']}")
        print(f"   - Total Cost: ${best_overall['total_cost']:,.2f}")
        print(f"   - Average Daily Cost: ${best_overall['average_daily_cost']:,.2f}")

if __name__ == "__main__":
    main() 