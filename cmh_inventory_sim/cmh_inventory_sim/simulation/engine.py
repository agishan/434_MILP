import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import Dict, List, Any
from collections import defaultdict
import logging

class SimulationEngine:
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
        
        print(f"\nInitializing Simulation Engine")
        print(f"   - Policy type: {type(policy).__name__}")
        print(f"   - Number of SKUs: {len(sku_df)}")
        print(f"   - Simulation periods: {len(demand_df['period'].unique())}")
        print(f"   - Total demand records: {len(demand_df)}")
        
        # Initialize inventory to cover first day demand
        self._initialize_inventory_simple()
        
        # Initialize policy inventory tracking if it has the method
        if hasattr(self.policy, 'initialize_inventory'):
            initial_inventory = {}
            for item_id in self.sku_df['item_id']:
                initial_inventory[item_id] = sum(
                    batch['quantity'] for batch in self.inventory[item_id].values()
                )
            self.policy.initialize_inventory(initial_inventory)
            print(f"   - Policy inventory tracking initialized")
        
    def _initialize_inventory_simple(self):
        """Initialize inventory to ensure we can meet first day's demand."""
        # Get first day's demand for each item
        first_day_demand = self.demand_df[self.demand_df['period'] == 1]
        
        print(f"\nInitializing inventory based on first day demand...")
        print(f"   - First day demand records: {len(first_day_demand)}")
        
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
            safety_stock_source = "calculated"
            safety_stock_columns = ['safety_stock', 'safety_stock_qty', 'min_stock', 'buffer_stock']
            for col in safety_stock_columns:
                if col in sku.index and pd.notnull(sku[col]):
                    safety_stock = sku[col]
                    safety_stock_source = f"data ({col})"
                    break
            
            # If no safety stock data, calculate a reasonable amount
            if safety_stock == 0:
                item_demand = self.demand_df[self.demand_df['item_id'] == item_id]['demand']
                if len(item_demand) > 0:
                    avg_demand = item_demand.mean()
                    safety_stock = self.config['safety_stock_days'] * avg_demand
                    safety_stock_source = f"calculated ({self.config['safety_stock_days']} days × {avg_demand:.2f} avg demand)"
                else:
                    safety_stock = 1.0  # Minimum
                    safety_stock_source = "calculated (minimum)"
            
            # Initial inventory = First day demand + Safety stock
            # This ensures we can definitely meet day 1 demand and have reserves
            initial_qty = first_day_qty + safety_stock
            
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
            
            # Log items with significant first-day demand
            if first_day_qty > 0:
                print(f"   - Item {item_id}: demand={first_day_qty:.2f}, safety={safety_stock:.2f} ({safety_stock_source}), "
                      f"initial={initial_qty:.2f}, value=${initial_value:.2f}")
        
        print(f"\nInventory initialization complete:")
        print(f"   - Items with first-day demand: {items_with_demand}")
        print(f"   - Total initial inventory value: ${total_initial_value:,.2f}")
        print(f"   - Average initial value per item: ${total_initial_value/len(self.sku_df):,.2f}")
    
    def run(self, num_days: int) -> pd.DataFrame:
        """Run the simulation for the specified number of days."""
        
        print(f"\nStarting simulation for {num_days} days...")
        print(f"   - Policy: {type(self.policy).__name__}")
        print(f"   - Lead time: {self.config['lead_time_days']} days")
        print(f"   - Expiry days: {self.config['expiry_days']} days")
        
        # Track simulation progress
        progress_interval = max(1, num_days // 10)  # Log every 10% or daily if short
        
        for day in range(1, num_days + 1):
            if day == 1 or day % progress_interval == 0:
                print(f"\nDay {day}/{num_days} ({day/num_days*100:.1f}%)")
            
            self.daily_metrics = {
                'day': day,
                'purchasing_cost': 0,
                'ordering_cost': 0,
                'holding_cost': 0,
                'transport_cost': 0,
                'waste_cost': 0,
                'orders_placed': 0,
                'pallets_shipped': 0,
                'pallet_utilization': [],
                'on_hand_value': 0,
                'on_hand_volume': 0,
                'stockouts': 0,
                'stockout_items': []
            }
            
            # Step 1: Receive arrivals
            arrivals_count = self._receive_arrivals(day)
            
            # Step 2: Remove expired inventory
            expired_count = self._remove_expired_inventory(day)
            
            # Step 3: Process demand and ship
            demand_processed = self._process_demand(day)
            
            # Step 4: Generate new orders
            orders_generated = self._generate_orders(day)
            
            # Step 5: Calculate daily holding costs
            self._calculate_holding_costs()
            
            # Step 6: Calculate inventory metrics
            self._calculate_inventory_metrics()
            
            # Log daily metrics
            self.metrics_log.append(self.daily_metrics.copy())
            
            # Detailed logging for first few days or milestone days
            if day <= 5 or day % progress_interval == 0:
                total_inventory_value = self.daily_metrics['on_hand_value']
                orders_placed = self.daily_metrics['orders_placed']
                total_cost = (self.daily_metrics['purchasing_cost'] + 
                             self.daily_metrics['ordering_cost'] + 
                             self.daily_metrics['holding_cost'] + 
                             self.daily_metrics['transport_cost'] + 
                             self.daily_metrics['waste_cost'])
                
                print(f"   Day {day} Summary:")
                print(f"      - Inventory value: ${total_inventory_value:,.0f}")
                print(f"      - Orders placed: {orders_placed}")
                print(f"      - Arrivals: {arrivals_count}")
                print(f"      - Expired items: {expired_count}")
                print(f"      - Demand processed: {demand_processed}")
                print(f"      - Daily cost: ${total_cost:.2f}")
                
                if self.daily_metrics['stockouts'] > 0:
                    print(f"      STOCKOUTS: {self.daily_metrics['stockouts']} items")
        
        # Final summary
        final_results = pd.DataFrame(self.metrics_log)
        total_cost = (final_results['purchasing_cost'].sum() + 
                     final_results['ordering_cost'].sum() + 
                     final_results['holding_cost'].sum() + 
                     final_results['transport_cost'].sum() + 
                     final_results['waste_cost'].sum())
        
        print(f"\nSimulation complete!")
        print(f"   - Total simulation cost: ${total_cost:,.2f}")
        print(f"   - Average daily cost: ${total_cost/num_days:,.2f}")
        print(f"   - Total orders placed: {final_results['orders_placed'].sum()}")
        print(f"   - Total stockouts: {final_results['stockouts'].sum()}")
        print(f"   - Peak inventory value: ${final_results['on_hand_value'].max():,.0f}")
        
        return final_results
    
    def _receive_arrivals(self, day: int):
        """Process incoming deliveries."""
        arriving_orders = [o for o in self.pending_orders if o['delivery_day'] == day]
        
        if arriving_orders:
            print(f"      Receiving {len(arriving_orders)} orders...")
        
        total_arrival_value = 0
        for order in arriving_orders:
            item_id = order['item_id']
            quantity = order['quantity']
            
            # Add to inventory with FIFO tracking
            batch_id = f"day_{day}_{item_id}_{len(self.inventory[item_id])}"
            self.inventory[item_id][batch_id] = {
                'quantity': quantity,
                'arrival_date': day,
                'expiry_date': day + self.config['expiry_days']
            }
            
            # Update purchasing cost
            sku = self.sku_df[self.sku_df['item_id'] == item_id].iloc[0]
            arrival_value = quantity * sku['purchasing_price']
            self.daily_metrics['purchasing_cost'] += arrival_value
            total_arrival_value += arrival_value
            
            # Update policy if it tracks on-order quantities
            if hasattr(self.policy, 'update_on_order'):
                self.policy.update_on_order(item_id, quantity)
        
        # Remove delivered orders from pending
        self.pending_orders = [o for o in self.pending_orders if o['delivery_day'] != day]
        
        if arriving_orders:
            print(f"         - Total arrival value: ${total_arrival_value:.2f}")
        
        return len(arriving_orders)
    
    def _remove_expired_inventory(self, day: int):
        """Remove and account for expired inventory."""
        expired_items = 0
        total_waste_value = 0
        
        for item_id in list(self.inventory.keys()):
            batches_to_remove = []
            
            for batch_id, batch_info in self.inventory[item_id].items():
                if batch_info['expiry_date'] <= day and batch_info['quantity'] > 0:
                    # Calculate waste cost
                    sku = self.sku_df[self.sku_df['item_id'] == item_id].iloc[0]
                    waste_cost = batch_info['quantity'] * sku['purchasing_price']
                    self.daily_metrics['waste_cost'] += waste_cost
                    total_waste_value += waste_cost
                    expired_items += 1
                    
                    batches_to_remove.append(batch_id)
            
            # Remove expired batches
            for batch_id in batches_to_remove:
                del self.inventory[item_id][batch_id]
        
        if expired_items > 0:
            print(f"      {expired_items} items expired (waste: ${total_waste_value:.2f})")
        
        return expired_items
    
    def _process_demand(self, day: int):
        """Process daily demand using FIFO - should not have stockouts with proper initialization."""
        demands = self.demand_df[self.demand_df['period'] == day]
        
        total_demand_value = 0
        items_processed = 0
        
        for _, demand_row in demands.iterrows():
            item_id = demand_row['item_id']
            demand_quantity = demand_row['demand']
            
            if demand_quantity <= 0:
                continue
            
            items_processed += 1
            
            # Get current inventory
            total_available = sum(batch['quantity'] for batch in self.inventory[item_id].values())
            
            # Check for potential stockout
            if total_available < demand_quantity:
                self.daily_metrics['stockouts'] += 1
                self.daily_metrics['stockout_items'].append(item_id)
                
                # This should not happen with proper initialization, but handle gracefully
                shortage = demand_quantity - total_available
                print(f"      Stockout on day {day} for {item_id}: "
                      f"demand={demand_quantity:.2f}, available={total_available:.2f}, "
                      f"shortage={shortage:.2f}")
                
                # Emergency replenishment
                emergency_qty = shortage + 10  # Add buffer
                self.inventory[item_id][f"emergency_{day}"] = {
                    'quantity': emergency_qty,
                    'arrival_date': day,
                    'expiry_date': day + self.config['expiry_days']
                }
                
                # Add emergency cost
                sku = self.sku_df[self.sku_df['item_id'] == item_id].iloc[0]
                emergency_cost = emergency_qty * sku['purchasing_price'] * 2.0  # 100% premium
                self.daily_metrics['purchasing_cost'] += emergency_cost
            
            # Ship using FIFO
            remaining_demand = demand_quantity
            batches = sorted(self.inventory[item_id].items(), 
                           key=lambda x: x[1]['arrival_date'])
            
            for batch_id, batch_info in batches:
                if remaining_demand <= 0:
                    break
                
                shipped = min(remaining_demand, batch_info['quantity'])
                batch_info['quantity'] -= shipped
                remaining_demand -= shipped
                
                # Remove empty batches
                if batch_info['quantity'] <= 0:
                    del self.inventory[item_id][batch_id]
            
            # Calculate demand value
            sku = self.sku_df[self.sku_df['item_id'] == item_id].iloc[0]
            demand_value = demand_quantity * sku['purchasing_price']
            total_demand_value += demand_value
            
            # Final verification
            if remaining_demand > 0.001:  # Allow tiny rounding errors
                raise ValueError(f"Critical error: Unresolved stockout for {item_id} on day {day}")
        
        if items_processed > 0:
            print(f"      Processed demand for {items_processed} items (value: ${total_demand_value:.2f})")
        
        return items_processed
    
    def _generate_orders(self, day: int):
        """Generate new orders based on policy."""
        # Get current inventory levels
        current_inventory = {}
        for item_id in self.sku_df['item_id']:
            current_inventory[item_id] = sum(
                batch['quantity'] for batch in self.inventory[item_id].values()
            )
        
        # Generate orders
        try:
            if hasattr(self.policy, 'generate_orders'):
                # EOQ policy
                orders = self.policy.generate_orders(current_inventory, day)
            else:
                # MIP policy
                # Create demand forecast in wide format (pivot table) as expected by MIP model
                demand_forecast = self.demand_df.pivot(
                    index='item_id', 
                    columns='period', 
                    values='demand'
                ).fillna(0)
                
                # Map simulation day to actual period number
                # Get the actual period number for this simulation day
                available_periods = sorted(demand_forecast.columns)
                if day <= len(available_periods):
                    current_period = available_periods[day - 1]  # day 1 -> first period, day 2 -> second period, etc.
                else:
                    # If we run out of periods, use the last available period
                    current_period = available_periods[-1]
                
                result = self.policy.solve(self.sku_df, demand_forecast, current_inventory, current_period)
                orders = result.get('orders', [])
        except Exception as e:
            print(f"      Order generation failed on day {day}: {e}")
            print(f"      Check sim_logs directory for detailed constraint failure logs")
            orders = []
        
        # Process orders
        total_volume = 0
        total_order_value = 0
        
        if orders:
            print(f"      Generated {len(orders)} orders...")
        
        for order in orders:
            self.pending_orders.append(order)
            self.daily_metrics['orders_placed'] += 1
            self.daily_metrics['ordering_cost'] += self.config['ordering_cost_F']
            
            # Calculate volume for pallet utilization
            sku = self.sku_df[self.sku_df['item_id'] == order['item_id']].iloc[0]
            order_volume = order['quantity'] * sku['volume']
            order_value = order['quantity'] * sku['purchasing_price']
            total_volume += order_volume
            total_order_value += order_value
            
            print(f"         - Order {order['item_id']}: {order['quantity']:.2f} units "
                  f"(vol: {order_volume:.2f}, value: ${order_value:.2f})")
        
        # Calculate transport cost and pallet utilization
        if orders:
            pallets_needed = max(1, np.ceil(total_volume / self.config['pallet_capacity_U']))
            self.daily_metrics['pallets_shipped'] = pallets_needed
            self.daily_metrics['transport_cost'] = pallets_needed * self.config['transport_cost_T']
            
            # Pallet utilization
            if pallets_needed > 0:
                utilization = (total_volume / (pallets_needed * self.config['pallet_capacity_U'])) * 100
                self.daily_metrics['pallet_utilization'] = [utilization]
            
            print(f"         - Total order value: ${total_order_value:.2f}")
            print(f"         - Pallets needed: {pallets_needed} (utilization: {utilization:.1f}%)")
        
        return len(orders)
    
    def _calculate_holding_costs(self):
        """Calculate daily holding costs."""
        total_holding_cost = 0
        
        for item_id in self.inventory:
            sku = self.sku_df[self.sku_df['item_id'] == item_id].iloc[0]
            total_quantity = sum(batch['quantity'] for batch in self.inventory[item_id].values())
            
            # Daily holding cost
            daily_holding_cost = (sku['holding_cost'] * self.config['holding_cost_rate'] * 
                                total_quantity) / 365
            self.daily_metrics['holding_cost'] += daily_holding_cost
            total_holding_cost += daily_holding_cost
        
        return total_holding_cost
    
    def _calculate_inventory_metrics(self):
        """Calculate inventory value and volume metrics."""
        total_value = 0
        total_volume = 0
        
        for item_id in self.inventory:
            sku = self.sku_df[self.sku_df['item_id'] == item_id].iloc[0]
            total_quantity = sum(batch['quantity'] for batch in self.inventory[item_id].values())
            
            total_value += total_quantity * sku['purchasing_price']
            total_volume += total_quantity * sku['volume']
        
        self.daily_metrics['on_hand_value'] = total_value
        self.daily_metrics['on_hand_volume'] = total_volume
    
    def get_inventory_summary(self) -> pd.DataFrame:
        """Get current inventory summary for debugging."""
        summary = []
        for item_id in self.inventory:
            total_qty = sum(batch['quantity'] for batch in self.inventory[item_id].values())
            sku = self.sku_df[self.sku_df['item_id'] == item_id].iloc[0]
            
            summary.append({
                'item_id': item_id,
                'quantity': total_qty,
                'value': total_qty * sku['purchasing_price'],
                'batches': len(self.inventory[item_id])
            })
        
        return pd.DataFrame(summary)