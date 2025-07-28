#!/usr/bin/env python3
"""
MIP Policy for inventory management using Mixed Integer Programming.
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Any
from collections import defaultdict
from cmh_inventory_sim.models.mip_model import MIPModel

class MIPPolicy:
    """MIP-based inventory policy using rolling horizon optimization."""
    
    def __init__(self, sku_df: pd.DataFrame, demand_df: pd.DataFrame, config: dict):
        """
        Initialize MIP policy.
        
        Args:
            sku_df: SKU data with costs and constraints
            demand_df: Demand forecast data
            config: Configuration dictionary
        """
        self.sku_df = sku_df
        self.demand_df = demand_df
        self.config = config
        
        # Initialize MIP model
        self.mip_model = MIPModel(config)
        
        # Initialize tracking dictionaries
        self.on_order = defaultdict(float)  # {item_id: quantity_on_order}
        self.last_order_day = defaultdict(int)  # {item_id: last_order_day}
        
        print(f"\nMIP Policy Initialization")
        print(f"   - Number of SKUs: {len(sku_df)}")
        print(f"   - MIP horizon: {config.get('mip_horizon', 'Not set')} periods")
        print(f"   - MIP time limit: {config.get('mip_time_limit', 'Not set')} seconds")
        print(f"   - MIP gap tolerance: {config.get('mip_gap', 'Not set')}")
        
        # Initialize inventory tracking
        self.initialize_inventory()
        
    def initialize_inventory(self, initial_inventory: Dict[str, float] = None):
        """Initialize inventory tracking for all items."""
        print(f"\nInitializing MIP Policy inventory tracking...")
        
        for _, sku in self.sku_df.iterrows():
            item_id = sku['item_id']
            self.on_order[item_id] = 0.0
            self.last_order_day[item_id] = 0
        
        print(f"   - Initialized tracking for {len(self.sku_df)} items")
        print(f"   - MIP Policy inventory tracking initialized")
    
    def generate_orders(self, current_inventory: Dict[str, float], day: int) -> List[Dict]:
        """
        Generate orders using MIP optimization.
        
        Args:
            current_inventory: Current on-hand inventory for each item
            day: Current simulation day
            
        Returns:
            List of order dictionaries
        """
        orders = []
        
        print(f"\nMIP Order Generation (Day {day})")
        print(f"   - Checking {len(current_inventory)} items for optimization...")
        
        try:
            # Prepare demand forecast for MIP model
            demand_forecast = self._prepare_demand_forecast(day)
            
            # Solve MIP model
            mip_solution = self.mip_model.solve(
                sku_df=self.sku_df,
                demand_forecast=demand_forecast,
                initial_inventory=current_inventory,
                current_day=day
            )
            
            # Extract orders from MIP solution
            if mip_solution and 'orders' in mip_solution:
                orders = mip_solution['orders']
                print(f"   - MIP generated {len(orders)} orders")
                
                # Update tracking
                for order in orders:
                    item_id = order['item_id']
                    quantity = order['quantity']
                    self.on_order[item_id] += quantity
                    self.last_order_day[item_id] = day
            else:
                print(f"   - MIP model returned no orders")
                
        except Exception as e:
            print(f"   - MIP optimization failed: {e}")
            print(f"   - Falling back to no orders")
        
        return orders
    
    def _prepare_demand_forecast(self, current_day: int) -> pd.DataFrame:
        """
        Prepare demand forecast for MIP model.
        
        Args:
            current_day: Current simulation day
            
        Returns:
            DataFrame with demand forecast
        """
        # Get demand data for the remaining periods
        remaining_demand = self.demand_df[
            self.demand_df['period'] >= current_day
        ].copy()
        
        # Pivot to wide format for MIP model
        if len(remaining_demand) > 0:
            demand_forecast = remaining_demand.pivot(
                index='item_id', 
                columns='period', 
                values='demand'
            ).fillna(0)
        else:
            # Create empty forecast if no demand data
            demand_forecast = pd.DataFrame(index=self.sku_df['item_id'])
        
        return demand_forecast
    
    def update_on_order(self, item_id: str, quantity: float):
        """Update on-order tracking when orders arrive."""
        self.on_order[item_id] = max(0, self.on_order[item_id] - quantity) 