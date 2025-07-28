#!/usr/bin/env python3
"""
Test script to demonstrate:
1. Safety stock source logging (data vs calculated)
2. Top 10 SKU filtering for testing
"""

import sys
import argparse
from pathlib import Path

# Add the project root to the path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from cmh_inventory_sim.load_data import load_data
from cmh_inventory_sim.simulation.engine import SimulationEngine
from cmh_inventory_sim.policies.eoq_policy import EOQPolicy
import yaml

def main():
    parser = argparse.ArgumentParser(description='Test safety stock logging and SKU filtering')
    parser.add_argument('--top-n', type=int, default=10, 
                       help='Number of top SKUs to use (default: 10)')
    parser.add_argument('--days', type=int, default=5,
                       help='Number of simulation days (default: 5)')
    args = parser.parse_args()
    print("=" * 60)
    print("TESTING: Safety Stock Source Logging + Top 10 SKU Filter")
    print("=" * 60)
    
    # Load configuration
    with open("config.yaml", 'r') as f:
        config = yaml.safe_load(f)
    
    print(f"\nConfiguration loaded:")
    print(f"   - Safety stock days: {config['safety_stock_days']}")
    print(f"   - Lead time: {config['lead_time_days']} days")
    print(f"   - Expiry days: {config['expiry_days']} days")
    
    # Load data with top N SKU filter
    print(f"\n{'='*60}")
    print(f"LOADING DATA (Top {args.top_n} SKUs by demand)")
    print(f"{'='*60}")
    
    sku_df, demand_df, J, items = load_data(top_n_skus=args.top_n)
    
    print(f"\n{'='*60}")
    print("INITIALIZING SIMULATION")
    print(f"{'='*60}")
    
    # Initialize policy
    policy = EOQPolicy(sku_df, demand_df, config)
    
    # Initialize simulation engine
    engine = SimulationEngine(sku_df, demand_df, config, policy)
    
    print(f"\n{'='*60}")
    print(f"RUNNING SIMULATION ({args.days} days)")
    print(f"{'='*60}")
    
    # Run simulation for specified days
    results = engine.run(args.days)
    
    print(f"\n{'='*60}")
    print("SIMULATION COMPLETE")
    print(f"{'='*60}")
    
    # Show summary
    print(f"\nSimulation Summary:")
    print(f"   - SKUs processed: {len(items)}")
    print(f"   - Simulation days: {args.days}")
    print(f"   - Total demand records: {len(demand_df)}")
    
    # Show safety stock summary
    print(f"\nSafety Stock Analysis:")
    print(f"   - Check the initialization logs above to see safety stock sources")
    print(f"   - Format: 'safety=X.XX (source)' where source is:")
    print(f"     * 'data (safety_stock)' - from CSV file")
    print(f"     * 'calculated (7 days × X.XX avg demand)' - computed from demand")
    print(f"     * 'calculated (minimum)' - fallback minimum value")

if __name__ == "__main__":
    main() 