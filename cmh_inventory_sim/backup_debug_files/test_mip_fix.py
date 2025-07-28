#!/usr/bin/env python3
"""
Test script to verify MIP model fixes work.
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

def main():
    print("=" * 80)
    print("TESTING MIP MODEL FIXES")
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
    
    # Create initial inventory
    initial_inventory = {}
    for _, sku in sku_df.iterrows():
        item_id = sku['item_id']
        # Set initial inventory to safety stock
        avg_demand = demand_forecast.loc[item_id].mean() if item_id in demand_forecast.index else 0
        safety_stock = config['safety_stock_days'] * avg_demand
        initial_inventory[item_id] = safety_stock
    
    print(f"\nInitial inventory:")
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

if __name__ == "__main__":
    main() 