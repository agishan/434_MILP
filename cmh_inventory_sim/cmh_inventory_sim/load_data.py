import pandas as pd
import numpy as np
from pathlib import Path
from typing import Tuple, List

def load_data(data_dir: Path = Path("data"), top_n_skus: int = None) -> Tuple[pd.DataFrame, pd.DataFrame, int, List[str]]:
    """
    Load and validate SKU and demand data.
    
    Args:
        data_dir: Path to data directory containing sku_data.csv and demand_data.csv
        top_n_skus: If provided, filter to only the top N SKUs by total demand (for testing)
    
    Returns:
        sku_df: DataFrame with SKU information
        demand_df: DataFrame with demand data
        J: Number of periods
        items: List of unique item IDs
    """
    print(f"\nLoading data from: {data_dir}")
    
    # Load SKU data
    print(f"\nLoading SKU data...")
    sku_file = data_dir / "sku_data.csv"
    if not sku_file.exists():
        raise FileNotFoundError(f"SKU data file not found: {sku_file}")
    
    sku_df = pd.read_csv(sku_file)
    print(f"   - Loaded {len(sku_df)} SKU records")
    print(f"   - Columns: {list(sku_df.columns)}")
    
    # Show SKU data summary
    print(f"   - Price range: ${sku_df['purchasing_price'].min():.2f} - ${sku_df['purchasing_price'].max():.2f}")
    print(f"   - Holding cost range: ${sku_df['holding_cost'].min():.2f} - ${sku_df['holding_cost'].max():.2f}")
    print(f"   - Volume range: {sku_df['volume'].min():.2f} - {sku_df['volume'].max():.2f}")
    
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
    
    # Check for problematic values
    zero_price = len(sku_df[sku_df['purchasing_price'] <= 0])
    zero_holding = len(sku_df[sku_df['holding_cost'] <= 0])
    zero_volume = len(sku_df[sku_df['volume'] <= 0])
    
    if zero_price > 0:
        print(f"   - {zero_price} SKUs with zero/negative purchasing price")
    if zero_holding > 0:
        print(f"   - {zero_holding} SKUs with zero/negative holding cost")
    if zero_volume > 0:
        print(f"   - {zero_volume} SKUs with zero/negative volume")
    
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
        print(f"   - {len(missing_demand)} SKUs have no demand data (will be filled with zeros)")
    
    # Filter for top N SKUs by total demand if requested
    if top_n_skus is not None:
        print(f"\nFiltering for top {top_n_skus} SKUs by total demand...")
        
        # Calculate total demand per SKU
        total_demand_by_sku = demand_df.groupby('item_id')['demand'].sum().sort_values(ascending=False)
        top_skus = total_demand_by_sku.head(top_n_skus).index.tolist()
        
        print(f"   - Top {top_n_skus} SKUs by total demand:")
        for i, sku_id in enumerate(top_skus, 1):
            total_demand = total_demand_by_sku[sku_id]
            print(f"     {i}. {sku_id}: {total_demand:.2f} total demand")
        
        # Filter SKU and demand data
        sku_df = sku_df[sku_df['item_id'].isin(top_skus)].copy()
        demand_df = demand_df[demand_df['item_id'].isin(top_skus)].copy()
        
        print(f"   - Filtered to {len(sku_df)} SKUs and {len(demand_df)} demand records")
    
    # Fill missing periods with zero demand
    items = list(sku_df['item_id'].unique())
    J = demand_df['period'].max()
    
    print(f"\nProcessing demand data...")
    print(f"   - Unique items: {len(items)}")
    print(f"   - Total periods: {J}")
    print(f"   - Expected total records: {len(items) * J}")
    
    # Create complete index
    full_index = pd.MultiIndex.from_product(
        [items, range(1, J + 1)], 
        names=['item_id', 'period']
    )
    
    # Reindex and fill missing values
    demand_df = demand_df.set_index(['item_id', 'period']).reindex(full_index, fill_value=0)
    demand_df = demand_df.reset_index()
    demand_df['demand'] = demand_df.get('demand', 0).fillna(0)
    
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