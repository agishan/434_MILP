#!/usr/bin/env python3
"""
Test script to force MIP model failure and test logging functionality.
"""

import sys
import pandas as pd
from pathlib import Path

# Add the project root to the path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from cmh_inventory_sim.load_data import load_data
from cmh_inventory_sim.models.mip_model import MIPModel
import yaml

def test_mip_logging_on_failure():
    """Test MIP logging when model fails due to insufficient inventory."""
    print("=" * 80)
    print("TESTING MIP LOGGING ON MODEL FAILURE")
    print("=" * 80)
    
    # Load configuration
    with open("config.yaml", 'r') as f:
        config = yaml.safe_load(f)
    
    # Reduce MIP parameters for testing
    config['mip_time_limit'] = 30  # 30 seconds
    config['mip_horizon'] = 7      # 7 days
    config['mip_gap'] = 0.01       # 1% gap
    
    print(f"\nConfiguration:")
    print(f"   - MIP horizon: {config['mip_horizon']} periods")
    print(f"   - MIP time limit: {config['mip_time_limit']} seconds")
    print(f"   - MIP gap tolerance: {config['mip_gap']}")
    
    # Load data with only top 3 SKUs for testing
    print(f"\nLoading test data (top 3 SKUs)...")
    sku_df, demand_df, J, items = load_data(top_n_skus=3)
    
    print(f"   - Test SKUs: {len(sku_df)}")
    print(f"   - Test periods: {J}")
    print(f"   - Test demand records: {len(demand_df)}")
    
    # Filter demand to last 7 periods
    last_periods = demand_df['period'].max() - 6
    test_demand_df = demand_df[demand_df['period'] >= last_periods].copy()
    
    print(f"   - Test periods range: {last_periods} - {demand_df['period'].max()}")
    print(f"   - Test demand records: {len(test_demand_df)}")
    
    # Create demand forecast in wide format
    demand_forecast = test_demand_df.pivot(
        index='item_id', 
        columns='period', 
        values='demand'
    ).fillna(0)
    
    print(f"\nDemand forecast shape: {demand_forecast.shape}")
    print(f"Demand forecast columns: {list(demand_forecast.columns)}")
    print(f"Demand forecast index: {list(demand_forecast.index)}")
    
    # Create INSUFFICIENT initial inventory to force failure
    initial_inventory = {}
    for _, sku in sku_df.iterrows():
        item_id = sku['item_id']
        
        # Get first day demand for this item in the test period
        first_day_qty = demand_forecast.loc[item_id, last_periods] if item_id in demand_forecast.index else 0
        
        # Calculate safety stock
        avg_demand = demand_forecast.loc[item_id].mean() if item_id in demand_forecast.index else 0
        safety_stock = config['safety_stock_days'] * avg_demand
        
        # Set initial inventory to be MUCH lower than required (this should cause failure)
        # Use only 10% of what's needed
        required_inventory = first_day_qty + safety_stock
        initial_qty = required_inventory * 0.1  # Only 10% of what's needed
        initial_qty = max(initial_qty, 0.1)  # Ensure minimum but very low
        
        initial_inventory[item_id] = initial_qty
    
    print(f"\nInitial inventory (INSUFFICIENT - should cause failure):")
    for item_id, inv in initial_inventory.items():
        first_day_demand = demand_forecast.loc[item_id, last_periods] if item_id in demand_forecast.index else 0
        avg_demand = demand_forecast.loc[item_id].mean() if item_id in demand_forecast.index else 0
        safety_stock = config['safety_stock_days'] * avg_demand
        required = first_day_demand + safety_stock
        print(f"   - {item_id}: {inv:.2f} units (needs {required:.2f}, gap: {required - inv:.2f})")
    
    # Test MIP model
    print(f"\nTesting MIP model (should fail due to insufficient inventory)...")
    try:
        mip_model = MIPModel(config)
        
        result = mip_model.solve(
            sku_df=sku_df,
            demand_forecast=demand_forecast,
            initial_inventory=initial_inventory,
            current_day=last_periods
        )
        
        print(f"\nMIP test SUCCESSFUL (unexpected)!")
        print(f"   - Orders generated: {len(result['orders'])}")
        print(f"   - Objective value: ${result['objective_value']:.2f}")
        print(f"   - Runtime: {result['runtime']:.2f} seconds")
        
    except Exception as e:
        print(f"\nMIP test failed as expected: {e}")
        print(f"   - This failure should have triggered the logging functionality")
        import traceback
        traceback.print_exc()

def test_mip_logging_with_extreme_constraints():
    """Test MIP logging with extreme constraint values that should cause infeasibility."""
    print("\n" + "=" * 80)
    print("TESTING MIP LOGGING WITH EXTREME CONSTRAINTS")
    print("=" * 80)
    
    # Load configuration
    with open("config.yaml", 'r') as f:
        config = yaml.safe_load(f)
    
    # Modify config to create extreme constraints
    config['mip_time_limit'] = 30
    config['mip_horizon'] = 5
    config['mip_gap'] = 0.01
    config['pallet_capacity_U'] = 1  # Extremely small pallet capacity
    config['safety_stock_days'] = 100  # Extremely high safety stock requirement
    
    print(f"\nModified configuration (extreme constraints):")
    print(f"   - Pallet capacity: {config['pallet_capacity_U']} (very small)")
    print(f"   - Safety stock days: {config['safety_stock_days']} (very high)")
    
    # Load data with only top 2 SKUs for testing
    print(f"\nLoading test data (top 2 SKUs)...")
    sku_df, demand_df, J, items = load_data(top_n_skus=2)
    
    # Filter demand to last 5 periods
    last_periods = demand_df['period'].max() - 4
    test_demand_df = demand_df[demand_df['period'] >= last_periods].copy()
    
    # Create demand forecast in wide format
    demand_forecast = test_demand_df.pivot(
        index='item_id', 
        columns='period', 
        values='demand'
    ).fillna(0)
    
    # Create reasonable initial inventory
    initial_inventory = {}
    for _, sku in sku_df.iterrows():
        item_id = sku['item_id']
        first_day_qty = demand_forecast.loc[item_id, last_periods] if item_id in demand_forecast.index else 0
        avg_demand = demand_forecast.loc[item_id].mean() if item_id in demand_forecast.index else 0
        safety_stock = config['safety_stock_days'] * avg_demand
        initial_qty = first_day_qty + safety_stock + (first_day_qty * 0.1)
        initial_qty = max(initial_qty, 1.0)
        initial_inventory[item_id] = initial_qty
    
    print(f"\nInitial inventory (reasonable levels):")
    for item_id, inv in initial_inventory.items():
        print(f"   - {item_id}: {inv:.2f} units")
    
    # Test MIP model
    print(f"\nTesting MIP model (should fail due to extreme constraints)...")
    try:
        mip_model = MIPModel(config)
        
        result = mip_model.solve(
            sku_df=sku_df,
            demand_forecast=demand_forecast,
            initial_inventory=initial_inventory,
            current_day=last_periods
        )
        
        print(f"\nMIP test SUCCESSFUL (unexpected)!")
        print(f"   - Orders generated: {len(result['orders'])}")
        print(f"   - Objective value: ${result['objective_value']:.2f}")
        
    except Exception as e:
        print(f"\nMIP test failed as expected: {e}")
        print(f"   - This failure should have triggered the logging functionality")

def main():
    """Run MIP logging tests."""
    print("MIP LOGGING TEST")
    print("=" * 80)
    
    # Test 1: Insufficient inventory
    test_mip_logging_on_failure()
    
    # Test 2: Extreme constraints
    test_mip_logging_with_extreme_constraints()
    
    print(f"\n{'='*80}")
    print("MIP LOGGING TEST COMPLETE")
    print(f"{'='*80}")
    print("Check the sim_logs directory for failed_constraints_*.log files")
    print("If no log files were created, there may be an issue with the logging functionality")

if __name__ == "__main__":
    main() 