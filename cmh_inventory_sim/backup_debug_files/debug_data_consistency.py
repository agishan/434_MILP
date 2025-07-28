#!/usr/bin/env python3
"""
Debug script to identify data consistency issues causing EOQ policy failures.
"""

import sys
import pandas as pd
from pathlib import Path

# Add the project root to the path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from cmh_inventory_sim.load_data import load_data
from cmh_inventory_sim.policies.eoq_policy import EOQPolicy
import yaml

def main():
    print("=" * 80)
    print("DEBUGGING: Data Consistency and EOQ Policy Issues")
    print("=" * 80)
    
    # Load configuration
    with open("config.yaml", 'r') as f:
        config = yaml.safe_load(f)
    
    print(f"\nConfiguration:")
    print(f"   - Safety stock days: {config['safety_stock_days']}")
    print(f"   - Lead time: {config['lead_time_days']} days")
    print(f"   - Ordering cost: ${config['ordering_cost_F']}")
    
    # Load data with top 10 SKUs
    print(f"\n{'='*80}")
    print("LOADING DATA (Top 10 SKUs)")
    print(f"{'='*80}")
    
    sku_df, demand_df, J, items = load_data(top_n_skus=10)
    
    print(f"\n{'='*80}")
    print("DATA CONSISTENCY ANALYSIS")
    print(f"{'='*80}")
    
    # Check SKU data
    print(f"\nSKU Data Analysis:")
    print(f"   - Total SKUs: {len(sku_df)}")
    print(f"   - SKU item_ids: {list(sku_df['item_id'])}")
    print(f"   - SKU columns: {list(sku_df.columns)}")
    
    # Check demand data
    print(f"\nDemand Data Analysis:")
    print(f"   - Total demand records: {len(demand_df)}")
    print(f"   - Unique items in demand: {len(demand_df['item_id'].unique())}")
    print(f"   - Demand item_ids: {list(demand_df['item_id'].unique())}")
    print(f"   - Demand columns: {list(demand_df.columns)}")
    
    # Check for mismatches
    sku_items = set(sku_df['item_id'])
    demand_items = set(demand_df['item_id'].unique())
    
    print(f"\nItem ID Consistency:")
    print(f"   - Items in SKU data: {len(sku_items)}")
    print(f"   - Items in demand data: {len(demand_items)}")
    print(f"   - Items in both: {len(sku_items & demand_items)}")
    print(f"   - Items only in SKU: {sku_items - demand_items}")
    print(f"   - Items only in demand: {demand_items - sku_items}")
    
    if sku_items != demand_items:
        print(f"\n⚠️  WARNING: Item ID mismatch detected!")
        print(f"   - Missing from demand: {sku_items - demand_items}")
        print(f"   - Extra in demand: {demand_items - sku_items}")
    
    # Check the specific failing item
    failing_item = 'ITEM01586'
    print(f"\nChecking specific failing item '{failing_item}':")
    print(f"   - In SKU data: {failing_item in sku_items}")
    print(f"   - In demand data: {failing_item in demand_items}")
    
    if failing_item in sku_items:
        sku_row = sku_df[sku_df['item_id'] == failing_item].iloc[0]
        print(f"   - SKU data for {failing_item}:")
        print(f"     * Purchasing price: ${sku_row['purchasing_price']}")
        print(f"     * Holding cost: ${sku_row['holding_cost']}")
        print(f"     * Volume: {sku_row['volume']}")
    
    if failing_item in demand_items:
        item_demand = demand_df[demand_df['item_id'] == failing_item]
        print(f"   - Demand data for {failing_item}:")
        print(f"     * Total demand records: {len(item_demand)}")
        print(f"     * Total demand: {item_demand['demand'].sum():.2f}")
        print(f"     * Average daily demand: {item_demand['demand'].mean():.2f}")
        print(f"     * Demand periods: {list(item_demand['period'].unique())}")
    
    print(f"\n{'='*80}")
    print("EOQ POLICY INITIALIZATION TEST")
    print(f"{'='*80}")
    
    try:
        # Initialize EOQ policy
        print(f"\nInitializing EOQ Policy...")
        policy = EOQPolicy(sku_df, demand_df, config)
        
        print(f"\nEOQ Policy initialized successfully!")
        print(f"   - EOQ params keys: {list(policy.eoq_params.keys())}")
        print(f"   - Number of EOQ params: {len(policy.eoq_params)}")
        
        # Check if failing item is in EOQ params
        if failing_item in policy.eoq_params:
            params = policy.eoq_params[failing_item]
            print(f"\nEOQ params for {failing_item}:")
            print(f"   - EOQ quantity: {params['eoq']:.2f}")
            print(f"   - Reorder point: {params['reorder_point']:.2f}")
            print(f"   - Avg daily demand: {params['avg_daily_demand']:.2f}")
        else:
            print(f"\n❌ {failing_item} NOT found in EOQ params!")
            print(f"   - Available items: {list(policy.eoq_params.keys())}")
        
        # Test inventory initialization
        print(f"\nTesting inventory initialization...")
        initial_inventory = {item_id: 100.0 for item_id in sku_df['item_id']}
        policy.initialize_inventory(initial_inventory)
        
        print(f"\nInventory initialized successfully!")
        print(f"   - Inventory keys: {list(policy.inventory_positions.keys())}")
        print(f"   - On-order keys: {list(policy.on_order.keys())}")
        
        # Test order generation
        print(f"\nTesting order generation...")
        current_inventory = {item_id: 50.0 for item_id in sku_df['item_id']}
        
        try:
            orders = policy.generate_orders(current_inventory, 1)
            print(f"   - Generated {len(orders)} orders successfully")
        except Exception as e:
            print(f"   ❌ Order generation failed: {e}")
            print(f"   - Current inventory keys: {list(current_inventory.keys())}")
            print(f"   - EOQ params keys: {list(policy.eoq_params.keys())}")
            print(f"   - On-order keys: {list(policy.on_order.keys())}")
            
            # Check for specific missing keys
            missing_in_eoq = set(current_inventory.keys()) - set(policy.eoq_params.keys())
            missing_in_on_order = set(current_inventory.keys()) - set(policy.on_order.keys())
            
            if missing_in_eoq:
                print(f"   - Items missing from EOQ params: {missing_in_eoq}")
            if missing_in_on_order:
                print(f"   - Items missing from on_order: {missing_in_on_order}")
        
    except Exception as e:
        print(f"\n❌ EOQ Policy initialization failed: {e}")
        import traceback
        traceback.print_exc()
    
    print(f"\n{'='*80}")
    print("DEBUGGING COMPLETE")
    print(f"{'='*80}")

if __name__ == "__main__":
    main() 