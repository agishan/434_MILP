#!/usr/bin/env python3
"""
Test script to debug MIP model infeasibility issues.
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

def test_mip_with_small_dataset():
    """Test MIP with a small subset of data to isolate issues."""
    print("=" * 80)
    print("TESTING MIP MODEL WITH SMALL DATASET")
    print("=" * 80)
    
    # Load configuration
    with open("config.yaml", 'r') as f:
        config = yaml.safe_load(f)
    
    # Reduce MIP parameters for testing
    config['mip_time_limit'] = 60  # 1 minute
    config['mip_horizon'] = 7      # 7 days
    config['mip_gap'] = 0.01       # 1% gap
    
    print(f"\nConfiguration:")
    print(f"   - MIP horizon: {config['mip_horizon']} periods")
    print(f"   - MIP time limit: {config['mip_time_limit']} seconds")
    print(f"   - MIP gap tolerance: {config['mip_gap']}")
    
    # Load data with only top 5 SKUs for testing
    print(f"\nLoading test data (top 5 SKUs)...")
    sku_df, demand_df, J, items = load_data(top_n_skus=5)
    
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
    
    # Create initial inventory using REALISTIC simulation logic
    initial_inventory = {}
    for _, sku in sku_df.iterrows():
        item_id = sku['item_id']
        
        # Get first day demand for this item in the test period
        first_day_qty = demand_forecast.loc[item_id, last_periods] if item_id in demand_forecast.index else 0
        
        # Calculate safety stock
        avg_demand = demand_forecast.loc[item_id].mean() if item_id in demand_forecast.index else 0
        safety_stock = config['safety_stock_days'] * avg_demand
        
        # Initial inventory = First day demand + Safety stock + 10% buffer (like real simulation)
        initial_qty = first_day_qty + safety_stock + (first_day_qty * 0.1)
        initial_qty = max(initial_qty, 1.0)  # Ensure minimum
        
        initial_inventory[item_id] = initial_qty
    
    print(f"\nInitial inventory (realistic simulation levels):")
    for item_id, inv in initial_inventory.items():
        print(f"   - {item_id}: {inv:.2f} units")
    
    # Test MIP model
    print(f"\nTesting MIP model...")
    try:
        mip_model = MIPModel(config)
        
        result = mip_model.solve(
            sku_df=sku_df,
            demand_forecast=demand_forecast,
            initial_inventory=initial_inventory,
            current_day=last_periods
        )
        
        print(f"\nMIP test successful!")
        print(f"   - Orders generated: {len(result['orders'])}")
        print(f"   - Objective value: ${result['objective_value']:.2f}")
        print(f"   - Runtime: {result['runtime']:.2f} seconds")
        
        if result['orders']:
            print(f"\nOrders:")
            for order in result['orders']:
                print(f"   - {order['item_id']}: {order['quantity']:.2f} units")
        
    except Exception as e:
        print(f"\nMIP test failed: {e}")
        import traceback
        traceback.print_exc()

def test_mip_constraint_analysis():
    """Test MIP with constraint analysis using realistic inventory levels."""
    print("\n" + "=" * 80)
    print("TESTING MIP MODEL CONSTRAINT ANALYSIS")
    print("=" * 80)
    
    # Load configuration
    with open("config.yaml", 'r') as f:
        config = yaml.safe_load(f)
    
    # Load data with only top 10 SKUs for testing
    print(f"\nLoading test data (top 10 SKUs)...")
    sku_df, demand_df, J, items = load_data(top_n_skus=10)
    
    print(f"   - Test SKUs: {len(sku_df)}")
    print(f"   - Test periods: {J}")
    
    # Filter demand to last 14 periods (MIP horizon)
    last_periods = demand_df['period'].max() - 13
    test_demand_df = demand_df[demand_df['period'] >= last_periods].copy()
    
    # Create demand forecast in wide format
    demand_forecast = test_demand_df.pivot(
        index='item_id', 
        columns='period', 
        values='demand'
    ).fillna(0)
    
    # Create initial inventory with REALISTIC strategies
    initial_inventory_strategies = {
        'simulation_default': {},  # Like real simulation
        'safety_stock_only': {},   # Just safety stock
        'high_inventory': {}       # 2x safety stock
    }
    
    for _, sku in sku_df.iterrows():
        item_id = sku['item_id']
        avg_demand = demand_forecast.loc[item_id].mean() if item_id in demand_forecast.index else 0
        first_day_qty = demand_forecast.loc[item_id, last_periods] if item_id in demand_forecast.index else 0
        
        # Safety stock
        safety_stock = config['safety_stock_days'] * avg_demand
        
        # Strategy 1: Simulation default (like real simulation)
        initial_inventory_strategies['simulation_default'][item_id] = first_day_qty + safety_stock + (first_day_qty * 0.1)
        
        # Strategy 2: Safety stock only
        initial_inventory_strategies['safety_stock_only'][item_id] = safety_stock
        
        # Strategy 3: High inventory
        initial_inventory_strategies['high_inventory'][item_id] = safety_stock * 2
    
    # Test each strategy
    for strategy_name, initial_inventory in initial_inventory_strategies.items():
        print(f"\n{'='*60}")
        print(f"TESTING STRATEGY: {strategy_name.upper()}")
        print(f"{'='*60}")
        
        print(f"Initial inventory summary:")
        total_inv = sum(initial_inventory.values())
        print(f"   - Total initial inventory: {total_inv:.2f} units")
        print(f"   - Average per SKU: {total_inv/len(initial_inventory):.2f} units")
        
        try:
            mip_model = MIPModel(config)
            
            result = mip_model.solve(
                sku_df=sku_df,
                demand_forecast=demand_forecast,
                initial_inventory=initial_inventory,
                current_day=last_periods
            )
            
            print(f"✅ Strategy {strategy_name} SUCCESSFUL!")
            print(f"   - Orders generated: {len(result['orders'])}")
            print(f"   - Objective value: ${result['objective_value']:.2f}")
            
        except Exception as e:
            print(f"❌ Strategy {strategy_name} FAILED: {e}")
            print(f"   - This helps identify if the issue is with initial inventory levels")

def main():
    """Run MIP debugging tests."""
    print("MIP MODEL DEBUGGING TESTS")
    print("=" * 80)
    
    # Test 1: Small dataset
    test_mip_with_small_dataset()
    
    # Test 2: Constraint analysis
    test_mip_constraint_analysis()
    
    print(f"\n{'='*80}")
    print("MIP DEBUGGING COMPLETE")
    print(f"{'='*80}")
    print("Check the output above to identify which constraints are causing infeasibility.")

if __name__ == "__main__":
    main() 