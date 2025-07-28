#!/usr/bin/env python3
"""
Check demand data in the last 30 periods to understand why no demand is being processed.
"""

import pandas as pd

def main():
    print("=" * 80)
    print("CHECKING DEMAND DATA IN LAST 30 PERIODS")
    print("=" * 80)
    
    # Load demand data
    demand_df = pd.read_csv('data/demand_data.csv')
    
    # Find last 30 periods
    max_period = demand_df['period'].max()
    last_30_start = max_period - 29
    
    print(f"\nDemand Data Overview:")
    print(f"   - Total periods: {demand_df['period'].min()} - {max_period}")
    print(f"   - Last 30 periods: {last_30_start} - {max_period}")
    print(f"   - Total demand records: {len(demand_df)}")
    
    # Filter to last 30 periods
    recent_demand = demand_df[demand_df['period'] >= last_30_start].copy()
    
    print(f"\nLast 30 Periods Analysis:")
    print(f"   - Recent demand records: {len(recent_demand)}")
    print(f"   - Recent total demand: {recent_demand['demand'].sum():.2f} units")
    print(f"   - Non-zero demand records: {len(recent_demand[recent_demand['demand'] > 0])}")
    print(f"   - Zero demand records: {len(recent_demand[recent_demand['demand'] == 0])}")
    print(f"   - Average demand per period: {recent_demand['demand'].sum() / 30:.2f} units")
    
    # Check demand by period
    print(f"\nDemand by Period (Last 30):")
    period_demand = recent_demand.groupby('period')['demand'].sum().reset_index()
    for _, row in period_demand.iterrows():
        print(f"   - Period {row['period']}: {row['demand']:.2f} units")
    
    # Check top items with demand
    print(f"\nTop 10 Items with Demand in Last 30 Periods:")
    item_demand = recent_demand.groupby('item_id')['demand'].sum().sort_values(ascending=False)
    for i, (item_id, demand) in enumerate(item_demand.head(10).items()):
        print(f"   {i+1}. {item_id}: {demand:.2f} units")
    
    # Check if there are any items with demand
    items_with_demand = item_demand[item_demand > 0]
    print(f"\nSummary:")
    print(f"   - Items with demand: {len(items_with_demand)}")
    print(f"   - Total demand volume: {items_with_demand.sum():.2f} units")
    
    if len(items_with_demand) == 0:
        print(f"\n⚠️  WARNING: No demand in last 30 periods!")
        print(f"   This explains why no replenishment is happening.")
        print(f"   The simulation is running with zero demand.")

if __name__ == "__main__":
    main() 