#!/usr/bin/env python3
"""
Debug script to check safety stock reading and access.
"""

import sys
import pandas as pd
from pathlib import Path

# Add the project root to the path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from cmh_inventory_sim.load_data import load_data
import yaml

def main():
    print("=" * 80)
    print("DEBUGGING: Safety Stock Reading and Access")
    print("=" * 80)
    
    # Load data with top 10 SKUs
    sku_df, demand_df, J, items = load_data(top_n_skus=10)
    
    print(f"\nSKU DataFrame Info:")
    print(f"   - Shape: {sku_df.shape}")
    print(f"   - Columns: {list(sku_df.columns)}")
    print(f"   - Safety stock column exists: {'safety_stock' in sku_df.columns}")
    
    # Check safety stock values
    print(f"\nSafety Stock Values:")
    for _, sku in sku_df.iterrows():
        item_id = sku['item_id']
        safety_stock = sku['safety_stock']
        print(f"   - {item_id}: {safety_stock}")
    
    # Test the problematic code
    print(f"\nTesting safety stock access logic:")
    for _, sku in sku_df.iterrows():
        item_id = sku['item_id']
        
        # Current problematic logic
        safety_stock = 0
        safety_stock_source = "calculated"
        safety_stock_columns = ['safety_stock', 'safety_stock_qty', 'min_stock', 'buffer_stock']
        
        print(f"\n   Testing {item_id}:")
        print(f"     - sku.index: {list(sku.index)}")
        print(f"     - 'safety_stock' in sku.index: {'safety_stock' in sku.index}")
        print(f"     - 'safety_stock' in sku: {'safety_stock' in sku}")
        print(f"     - sku['safety_stock']: {sku['safety_stock']}")
        print(f"     - pd.notnull(sku['safety_stock']): {pd.notnull(sku['safety_stock'])}")
        
        for col in safety_stock_columns:
            print(f"     - Checking column '{col}':")
            print(f"       * col in sku.index: {col in sku.index}")
            print(f"       * col in sku: {col in sku}")
            if col in sku.index:
                print(f"       * sku[col]: {sku[col]}")
                print(f"       * pd.notnull(sku[col]): {pd.notnull(sku[col])}")
                if pd.notnull(sku[col]):
                    safety_stock = sku[col]
                    safety_stock_source = f"data ({col})"
                    print(f"       * ✅ Found safety stock: {safety_stock} from {col}")
                    break
            else:
                print(f"       * ❌ Column not found")
        
        print(f"     - Final result: safety_stock={safety_stock}, source={safety_stock_source}")
        
        # Only test first 3 items to avoid too much output
        if item_id in ['ITEM01586', 'ITEM00135', 'ITEM00161']:
            break
    
    print(f"\n{'='*80}")
    print("DEBUGGING COMPLETE")
    print(f"{'='*80}")

if __name__ == "__main__":
    main() 