import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import Dict, List, Any
from collections import defaultdict
import logging

class SimulationEngineQuiet:
    def __init__(self, sku_df: pd.DataFrame, demand_df: pd.DataFrame, config: dict, policy: Any):
        self.sku_df = sku_df
        self.demand_df = demand_df
        self.config = config
        self.policy = policy
        
        # Initialize inventory tracking
        self.inventory = defaultdict(lambda: defaultdict(dict))  # {item_id: {batch_id: batch_info}}
        self.pending_orders = []  # Orders in transit
        self.metrics_log = []
        self.daily_metrics = {}
        
        print(f"Initializing Simulation Engine (Quiet Mode)")
        print(f"   - Policy: {type(policy).__name__}")
        print(f"   - SKUs: {len(sku_df)}")
        print(f"   - Periods: {len(demand_df['period'].unique())}")
        
        # Initialize inventory to cover first day demand
        self._initialize_inventory_simple()
        
    def _initialize_inventory_simple(self):
        """Initialize inventory to ensure we can meet first day's demand."""
        # Get first day's demand for each item
        first_day_demand = self.demand_df[self.demand_df['period'] == 1]
        
        print(f"Initializing inventory...")
        
        total_initial_value = 0
        items_with_demand = 0
        
        for _, sku in self.sku_df.iterrows():
            item_id = sku['item_id']
            
            # Get first day demand for this item
            item_first_day = first_day_demand[first_day_demand['item_id'] == item_id]
            if len(item_first_day) > 0:
                first_day_qty = item_first_day['demand'].iloc[0]
                items_with_demand += 1
            else:
                first_day_qty = 0
            
            # Get safety stock if available
            safety_stock = 0
            safety_stock_columns = ['safety_stock', 'safety_stock_qty', 'min_stock', 'buffer_stock']
            for col in safety_stock_columns:
                if col in sku.index and pd.notnull(sku[col]):
                    safety_stock = sku[col]
                    break
            
            # If no safety stock data, calculate a reasonable amount
            if safety_stock == 0:
                item_demand = self.demand_df[self.demand_df['item_id'] == item_id]['demand']
                if len(item_demand) > 0:
                    avg_demand = item_demand.mean()
                    safety_stock = self.config['safety_stock_days'] * avg_demand
                else:
                    safety_stock = 1.0  # Minimum
            
            # Initial inventory = First day demand + Safety stock + small buffer
            initial_qty = first_day_qty + safety_stock + (first_day_qty * 0.1)  # 10% buffer
            
            # Ensure minimum inventory
            initial_qty = max(initial_qty, 1.0)
            
            # Add initial inventory as a batch
            self.inventory[item_id]['initial_batch'] = {
                'quantity': initial_qty,
                'arrival_date': 0,
                'expiry_date': self.config['expiry_days']
            }
            
            # Calculate initial value
            initial_value = initial_qty * sku['purchasing_price']
            total_initial_value += initial_value
        
        print(f"Inventory initialized: {items_with_demand} items, ${total_initial_value:,.0f} value")
    
    def run(self, num_days: int) -> pd.DataFrame:
        """Run the simulation for the specified number of days."""
        
        print(f"Starting simulation for {num_days} days...")
        
        # Initialize daily metrics
        self.daily_metrics = {
            'day': [],
            'inventory_value': [],
            'orders_placed': [],
            'arrivals': [],
            'expired_items': [],
            'demand_processed': [],
            'daily_cost': [],
            'purchasing_cost': [],
            'ordering_cost': [],
            'holding_cost': [],
            'transport_cost': [],
            'waste_cost': [],
            'stockouts': [],
            'pallet_utilization': []
        }
        
        # Run simulation day by day
        for day in range(1, num_days + 1):
            if day % 10 == 0 or day == 1:  # Show progress every 10 days
                print(f"  Day {day}/{num_days} ({day/num_days*100:.1f}%)")
            
            # Process the day
            self._process_day(day)
        
        print(f"Simulation complete!")
        
        # Convert to DataFrame
        results_df = pd.DataFrame(self.daily_metrics)
        return results_df
    
    def _process_day(self, day: int):
        """Process a single day of the simulation."""
        # Receive arrivals
        self._receive_arrivals(day)
        
        # Remove expired inventory
        self._remove_expired_inventory(day)
        
        # Process demand
        self._process_demand(day)
        
        # Generate orders
        self._generate_orders(day)
        
        # Calculate costs and metrics
        self._calculate_holding_costs()
        self._calculate_inventory_metrics()
        
        # Record daily metrics
        self._record_daily_metrics(day)
    
    def _receive_arrivals(self, day: int):
        """Process order arrivals for the current day."""
        arrivals = [order for order in self.pending_orders if order['arrival_day'] == day]
        self.pending_orders = [order for order in self.pending_orders if order['arrival_day'] > day]
        
        for arrival in arrivals:
            item_id = arrival['item_id']
            quantity = arrival['quantity']
            
            # Add to inventory
            batch_id = f"order_{day}_{item_id}"
            self.inventory[item_id][batch_id] = {
                'quantity': quantity,
                'arrival_date': day,
                'expiry_date': day + self.config['expiry_days']
            }
    
    def _remove_expired_inventory(self, day: int):
        """Remove expired inventory."""
        expired_count = 0
        for item_id in list(self.inventory.keys()):
            for batch_id in list(self.inventory[item_id].keys()):
                batch = self.inventory[item_id][batch_id]
                if batch['expiry_date'] < day:
                    expired_count += batch['quantity']
                    del self.inventory[item_id][batch_id]
        
        # Store expired count for metrics
        self.expired_count = expired_count
    
    def _process_demand(self, day: int):
        """Process demand for the current day."""
        day_demand = self.demand_df[self.demand_df['period'] == day]
        
        total_demand_value = 0
        stockouts = 0
        
        for _, demand_record in day_demand.iterrows():
            item_id = demand_record['item_id']
            demand_qty = demand_record['demand']
            
            # Calculate available inventory
            available_qty = sum(batch['quantity'] for batch in self.inventory[item_id].values())
            
            if available_qty >= demand_qty:
                # Satisfy demand
                remaining_demand = demand_qty
                
                # Consume from inventory (FIFO)
                for batch_id in list(self.inventory[item_id].keys()):
                    if remaining_demand <= 0:
                        break
                    
                    batch = self.inventory[item_id][batch_id]
                    consume_qty = min(remaining_demand, batch['quantity'])
                    
                    batch['quantity'] -= consume_qty
                    remaining_demand -= consume_qty
                    
                    # Remove empty batches
                    if batch['quantity'] <= 0:
                        del self.inventory[item_id][batch_id]
                
                # Calculate demand value
                sku_info = self.sku_df[self.sku_df['item_id'] == item_id].iloc[0]
                demand_value = demand_qty * sku_info['purchasing_price']
                total_demand_value += demand_value
            else:
                # Stockout
                stockouts += 1
        
        # Store metrics
        self.demand_processed = len(day_demand)
        self.demand_value = total_demand_value
        self.stockouts = stockouts
    
    def _generate_orders(self, day: int):
        """Generate orders using the policy."""
        try:
            orders = self.policy.generate_orders(day, self.inventory, self.pending_orders)
            
            # Process orders
            orders_placed = 0
            for order in orders:
                item_id = order['item_id']
                quantity = order['quantity']
                
                # Add to pending orders
                arrival_day = day + self.config['lead_time_days']
                self.pending_orders.append({
                    'item_id': item_id,
                    'quantity': quantity,
                    'order_day': day,
                    'arrival_day': arrival_day
                })
                orders_placed += 1
            
            self.orders_placed = orders_placed
            
        except Exception as e:
            print(f"Order generation failed on day {day}: {e}")
            self.orders_placed = 0
    
    def _calculate_holding_costs(self):
        """Calculate holding costs for current inventory."""
        total_holding_cost = 0
        
        for item_id, batches in self.inventory.items():
            sku_info = self.sku_df[self.sku_df['item_id'] == item_id].iloc[0]
            item_value = sku_info['purchasing_price']
            
            for batch in batches.values():
                quantity = batch['quantity']
                batch_value = quantity * item_value
                daily_holding_cost = batch_value * (self.config['holding_cost_rate'] / 365)
                total_holding_cost += daily_holding_cost
        
        self.holding_cost = total_holding_cost
    
    def _calculate_inventory_metrics(self):
        """Calculate inventory metrics."""
        total_inventory_value = 0
        total_quantity = 0
        
        for item_id, batches in self.inventory.items():
            sku_info = self.sku_df[self.sku_df['item_id'] == item_id].iloc[0]
            item_value = sku_info['purchasing_price']
            
            for batch in batches.values():
                quantity = batch['quantity']
                batch_value = quantity * item_value
                total_inventory_value += batch_value
                total_quantity += quantity
        
        self.inventory_value = total_inventory_value
        self.total_quantity = total_quantity
    
    def _record_daily_metrics(self, day: int):
        """Record metrics for the current day."""
        # Calculate costs
        purchasing_cost = self.demand_value if hasattr(self, 'demand_value') else 0
        ordering_cost = self.orders_placed * self.config['ordering_cost_F'] if hasattr(self, 'orders_placed') else 0
        holding_cost = self.holding_cost if hasattr(self, 'holding_cost') else 0
        transport_cost = self.orders_placed * self.config['transport_cost_T'] if hasattr(self, 'orders_placed') else 0
        waste_cost = self.expired_count * 10  # Simple waste cost calculation
        
        daily_cost = purchasing_cost + ordering_cost + holding_cost + transport_cost + waste_cost
        
        # Record metrics
        self.daily_metrics['day'].append(day)
        self.daily_metrics['inventory_value'].append(self.inventory_value if hasattr(self, 'inventory_value') else 0)
        self.daily_metrics['orders_placed'].append(self.orders_placed if hasattr(self, 'orders_placed') else 0)
        self.daily_metrics['arrivals'].append(len([o for o in self.pending_orders if o['arrival_day'] == day]))
        self.daily_metrics['expired_items'].append(self.expired_count if hasattr(self, 'expired_count') else 0)
        self.daily_metrics['demand_processed'].append(self.demand_processed if hasattr(self, 'demand_processed') else 0)
        self.daily_metrics['daily_cost'].append(daily_cost)
        self.daily_metrics['purchasing_cost'].append(purchasing_cost)
        self.daily_metrics['ordering_cost'].append(ordering_cost)
        self.daily_metrics['holding_cost'].append(holding_cost)
        self.daily_metrics['transport_cost'].append(transport_cost)
        self.daily_metrics['waste_cost'].append(waste_cost)
        self.daily_metrics['stockouts'].append(self.stockouts if hasattr(self, 'stockouts') else 0)
        self.daily_metrics['pallet_utilization'].append([0.8])  # Placeholder
    
    def get_inventory_summary(self) -> pd.DataFrame:
        """Get a summary of current inventory."""
        summary_data = []
        
        for item_id, batches in self.inventory.items():
            total_quantity = sum(batch['quantity'] for batch in batches.values())
            if total_quantity > 0:
                sku_info = self.sku_df[self.sku_df['item_id'] == item_id].iloc[0]
                total_value = total_quantity * sku_info['purchasing_price']
                
                summary_data.append({
                    'item_id': item_id,
                    'quantity': total_quantity,
                    'value': total_value,
                    'batches': len(batches)
                })
        
        return pd.DataFrame(summary_data) 