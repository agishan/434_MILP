#!/usr/bin/env python3
"""
Test script to run actual simulation with problematic data to test logging.
"""

import sys
import pandas as pd
from pathlib import Path

# Add the project root to the path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from cmh_inventory_sim.load_data import load_data
from cmh_inventory_sim.models.mip_model import MIPModel
from cmh_inventory_sim.simulation.engine import SimulationEngine
import yaml

def test_simulation_with_problematic_data():
    """Test simulation with data that should cause MIP failures."""
    print("=" * 80)
    print("TESTING SIMULATION WITH PROBLEMATIC DATA")
    print("=" * 80)
    
    # Load configuration
    with open("config.yaml", 'r') as f:
        config = yaml.safe_load(f)
    
    # Modify config to create problematic conditions
    config['mip_time_limit'] = 30  # Short time limit
    config['mip_horizon'] = 5      # Short horizon
    config['mip_gap'] = 0.01
    config['pallet_capacity_U'] = 100  # Very small pallet capacity
    config['safety_stock_days'] = 50   # Very high safety stock requirement
    
    print(f"\nModified configuration (problematic):")
    print(f"   - Pallet capacity: {config['pallet_capacity_U']} (very small)")
    print(f"   - Safety stock days: {config['safety_stock_days']} (very high)")
    print(f"   - MIP time limit: {config['mip_time_limit']} seconds")
    
    # Load data with only top 5 SKUs for testing
    print(f"\nLoading test data (top 5 SKUs)...")
    sku_df, demand_df, J, items = load_data(top_n_skus=5)
    
    print(f"   - Test SKUs: {len(sku_df)}")
    print(f"   - Test periods: {J}")
    
    # Filter demand to last 20 periods for simulation
    last_periods = demand_df['period'].max() - 19
    test_demand_df = demand_df[demand_df['period'] >= last_periods].copy()
    
    print(f"   - Simulation periods: {last_periods} - {demand_df['period'].max()}")
    print(f"   - Demand records: {len(test_demand_df)}")
    
    # Create MIP model
    print(f"\nCreating MIP model...")
    mip_model = MIPModel(config)
    
    # Create simulation engine
    print(f"\nCreating simulation engine...")
    engine = SimulationEngine(sku_df, test_demand_df, config, mip_model)
    
    # Run simulation for a few days
    print(f"\nRunning simulation for 10 days...")
    try:
        results = engine.run(num_days=10)
        print(f"\nSimulation completed successfully!")
        print(f"   - Results shape: {results.shape}")
        
    except Exception as e:
        print(f"\nSimulation failed: {e}")
        print(f"   - This is expected with problematic data")
        import traceback
        traceback.print_exc()

def test_direct_mip_failure():
    """Test direct MIP model failure to verify logging."""
    print(f"\n" + "=" * 80)
    print("TESTING DIRECT MIP MODEL FAILURE")
    print("=" * 80)
    
    # Load configuration
    with open("config.yaml", 'r') as f:
        config = yaml.safe_load(f)
    
    # Modify config to create infeasible conditions
    config['mip_time_limit'] = 30
    config['mip_horizon'] = 3
    config['pallet_capacity_U'] = 1  # Extremely small
    config['safety_stock_days'] = 100  # Extremely high
    
    # Load data with only top 3 SKUs
    print(f"\nLoading test data (top 3 SKUs)...")
    sku_df, demand_df, J, items = load_data(top_n_skus=3)
    
    # Filter demand to last 5 periods
    last_periods = demand_df['period'].max() - 4
    test_demand_df = demand_df[demand_df['period'] >= last_periods].copy()
    
    # Create demand forecast in wide format
    demand_forecast = test_demand_df.pivot(
        index='item_id', 
        columns='period', 
        values='demand'
    ).fillna(0)
    
    # Create initial inventory with insufficient levels
    initial_inventory = {}
    for _, sku in sku_df.iterrows():
        item_id = sku['item_id']
        first_day_qty = demand_forecast.loc[item_id, last_periods] if item_id in demand_forecast.index else 0
        avg_demand = demand_forecast.loc[item_id].mean() if item_id in demand_forecast.index else 0
        safety_stock = config['safety_stock_days'] * avg_demand
        required = first_day_qty + safety_stock
        initial_qty = required * 0.05  # Only 5% of what's needed
        initial_inventory[item_id] = max(initial_qty, 0.1)
    
    print(f"\nInitial inventory (insufficient):")
    for item_id, inv in initial_inventory.items():
        first_day_demand = demand_forecast.loc[item_id, last_periods] if item_id in demand_forecast.index else 0
        avg_demand = demand_forecast.loc[item_id].mean() if item_id in demand_forecast.index else 0
        safety_stock = config['safety_stock_days'] * avg_demand
        required = first_day_demand + safety_stock
        print(f"   - {item_id}: {inv:.2f} units (needs {required:.2f}, gap: {required - inv:.2f})")
    
    # Test MIP model directly
    print(f"\nTesting MIP model directly (should fail)...")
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
        
    except Exception as e:
        print(f"\nMIP test failed as expected: {e}")
        print(f"   - This should have created a log file")

def main():
    """Run simulation logging tests."""
    print("SIMULATION LOGGING TEST")
    print("=" * 80)
    
    # Test 1: Direct MIP failure
    test_direct_mip_failure()
    
    # Test 2: Simulation with problematic data
    test_simulation_with_problematic_data()
    
    print(f"\n{'='*80}")
    print("SIMULATION LOGGING TEST COMPLETE")
    print(f"{'='*80}")
    print("Check the sim_logs directory for failed_constraints_*.log files")
    print("If log files were created, the logging fix is working correctly")

if __name__ == "__main__":
    main() 