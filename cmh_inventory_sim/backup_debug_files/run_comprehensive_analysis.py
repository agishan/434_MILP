#!/usr/bin/env python3
"""
Comprehensive analysis comparing EOQ and MIP policies on all SKUs.
Runs both policies on the last 30 days of demand data.
"""

import sys
import argparse
import time
from pathlib import Path
import pandas as pd
import yaml

# Add the project root to the path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from cmh_inventory_sim.load_data import load_data
from cmh_inventory_sim.simulation.engine import SimulationEngine
from cmh_inventory_sim.policies.eoq_policy import EOQPolicy
from cmh_inventory_sim.policies.mip_policy import MIPPolicy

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

def run_policy_analysis(policy_name: str, policy_class, sku_df: pd.DataFrame, 
                       demand_df: pd.DataFrame, config: dict, days: int) -> dict:
    """
    Run analysis for a specific policy.
    
    Args:
        policy_name: Name of the policy (EOQ or MIP)
        policy_class: Policy class to instantiate
        sku_df: SKU data
        demand_df: Demand data
        config: Configuration
        days: Number of simulation days
        
    Returns:
        Dictionary with results
    """
    print(f"\n{'='*80}")
    print(f"RUNNING {policy_name.upper()} POLICY ANALYSIS")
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
        
        # Calculate metrics
        total_cost = (results['purchasing_cost'].sum() + 
                     results['ordering_cost'].sum() + 
                     results['holding_cost'].sum() + 
                     results['transport_cost'].sum() + 
                     results['waste_cost'].sum())
        
        runtime = time.time() - start_time
        
        # Compile results
        policy_results = {
            'policy': policy_name,
            'total_cost': total_cost,
            'average_daily_cost': total_cost / days,
            'total_orders': results['orders_placed'].sum(),
            'total_stockouts': results['stockouts'].sum(),
            'peak_inventory_value': results['on_hand_value'].max(),
            'average_inventory_value': results['on_hand_value'].mean(),
            'runtime_seconds': runtime,
            'simulation_days': days,
            'skus_processed': len(sku_df)
        }
        
        print(f"\n{policy_name} Analysis Complete!")
        print(f"   - Total cost: ${total_cost:,.2f}")
        print(f"   - Average daily cost: ${total_cost/days:,.2f}")
        print(f"   - Total orders: {results['orders_placed'].sum()}")
        print(f"   - Total stockouts: {results['stockouts'].sum()}")
        print(f"   - Runtime: {runtime:.2f} seconds")
        
        return policy_results
        
    except Exception as e:
        print(f"\n{policy_name} analysis failed: {e}")
        runtime = time.time() - start_time
        return {
            'policy': policy_name,
            'total_cost': float('inf'),
            'average_daily_cost': float('inf'),
            'total_orders': 0,
            'total_stockouts': 0,
            'peak_inventory_value': 0,
            'average_inventory_value': 0,
            'runtime_seconds': runtime,
            'simulation_days': days,
            'skus_processed': len(sku_df),
            'error': str(e)
        }

def main():
    parser = argparse.ArgumentParser(description='Run comprehensive EOQ vs MIP analysis')
    parser.add_argument('--days', type=int, default=30,
                        help='Number of simulation days (default: 30)')
    parser.add_argument('--output', type=str, default='comprehensive_analysis_results.csv',
                        help='Output file for results (default: comprehensive_analysis_results.csv)')
    parser.add_argument('--policies', nargs='+', choices=['EOQ', 'MIP', 'BOTH'], default=['BOTH'],
                        help='Which policies to run (default: BOTH)')
    args = parser.parse_args()
    
    print("=" * 80)
    print("COMPREHENSIVE ANALYSIS: EOQ vs MIP Policies")
    print("=" * 80)
    
    # Load configuration
    with open("config.yaml", 'r') as f:
        config = yaml.safe_load(f)
    
    print(f"\nConfiguration loaded:")
    print(f"   - Safety stock days: {config['safety_stock_days']}")
    print(f"   - Lead time: {config['lead_time_days']} days")
    print(f"   - MIP horizon: {config['mip_horizon']} periods")
    print(f"   - MIP time limit: {config['mip_time_limit']} seconds")
    
    # Load data with last month filter
    print(f"\n{'='*80}")
    print("LOADING DATA (All SKUs, Last Month Only)")
    print(f"{'='*80}")
    
    sku_df, demand_df, J, items = load_data_last_month()
    
    # Run policy analyses
    all_results = []
    
    if 'EOQ' in args.policies or 'BOTH' in args.policies:
        eoq_results = run_policy_analysis('EOQ', EOQPolicy, sku_df, demand_df, config, args.days)
        all_results.append(eoq_results)
    
    if 'MIP' in args.policies or 'BOTH' in args.policies:
        mip_results = run_policy_analysis('MIP', MIPPolicy, sku_df, demand_df, config, args.days)
        all_results.append(mip_results)
    
    # Save results
    results_df = pd.DataFrame(all_results)
    results_df.to_csv(args.output, index=False)
    print(f"\nResults saved to: {args.output}")
    
    # Print comparison
    print(f"\n{'='*80}")
    print("POLICY COMPARISON SUMMARY")
    print(f"{'='*80}")
    
    if len(results_df) > 1:
        print(f"\nPerformance Comparison:")
        print(f"{'Policy':<10} {'Total Cost':<15} {'Daily Cost':<15} {'Orders':<8} {'Stockouts':<10} {'Runtime':<10}")
        print(f"{'-'*80}")
        
        for _, row in results_df.iterrows():
            cost_str = f"${row['total_cost']:,.0f}" if row['total_cost'] != float('inf') else "FAILED"
            daily_str = f"${row['average_daily_cost']:,.0f}" if row['average_daily_cost'] != float('inf') else "FAILED"
            runtime_str = f"{row['runtime_seconds']:.1f}s"
            
            print(f"{row['policy']:<10} {cost_str:<15} {daily_str:<15} {row['total_orders']:<8} {row['total_stockouts']:<10} {runtime_str:<10}")
        
        # Find best policy
        valid_results = results_df[results_df['total_cost'] != float('inf')]
        if len(valid_results) > 0:
            best_policy = valid_results.loc[valid_results['total_cost'].idxmin()]
            print(f"\nBest Performing Policy: {best_policy['policy']}")
            print(f"   - Total Cost: ${best_policy['total_cost']:,.2f}")
            print(f"   - Average Daily Cost: ${best_policy['average_daily_cost']:,.2f}")
            print(f"   - Runtime: {best_policy['runtime_seconds']:.2f} seconds")
        
        # Cost savings analysis
        if len(valid_results) > 1:
            min_cost = valid_results['total_cost'].min()
            max_cost = valid_results['total_cost'].max()
            cost_savings = max_cost - min_cost
            savings_pct = (cost_savings / max_cost) * 100
            
            print(f"\nCost Savings Analysis:")
            print(f"   - Cost difference: ${cost_savings:,.2f}")
            print(f"   - Percentage savings: {savings_pct:.1f}%")
    
    print(f"\nAnalysis complete!")
    print(f"   - Results file: {args.output}")
    print(f"   - SKUs analyzed: {len(sku_df)}")
    print(f"   - Simulation period: {args.days} days")

if __name__ == "__main__":
    main() 