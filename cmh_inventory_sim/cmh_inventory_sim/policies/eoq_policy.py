import numpy as np
import pandas as pd
from typing import Dict, List, Tuple

class EOQPolicy:
    def __init__(self, sku_df: pd.DataFrame, demand_df: pd.DataFrame, config: dict):
        self.sku_df = sku_df
        self.demand_df = demand_df
        self.config = config
        
        print(f"\nInitializing EOQ Policy")
        print(f"   - Number of SKUs: {len(sku_df)}")
        print(f"   - Ordering cost (F): ${config['ordering_cost_F']}")
        print(f"   - Holding cost rate: {config['holding_cost_rate']}")
        print(f"   - Safety stock days: {config['safety_stock_days']}")
        
        # Pre-calculate EOQ parameters
        self._calculate_eoq_parameters()
        
        # Track inventory positions
        self.inventory_positions = {}
        self.on_order = {}
        
    def _calculate_eoq_parameters(self):
        """Pre-compute EOQ quantities and reorder points for all items."""
        self.eoq_params = {}
        
        print(f"\nCalculating EOQ parameters for all SKUs...")
        
        total_annual_demand = 0
        items_with_demand = 0
        
        for _, sku in self.sku_df.iterrows():
            item_id = sku['item_id']
            
            # Calculate annual demand
            item_demand = self.demand_df[self.demand_df['item_id'] == item_id]
            avg_daily_demand = item_demand['demand'].mean()
            annual_demand = avg_daily_demand * 365
            
            if annual_demand > 0:
                items_with_demand += 1
                total_annual_demand += annual_demand
            
            # EOQ formula: sqrt(2 * D * F / h)
            F = self.config['ordering_cost_F']
            h = sku['holding_cost'] * self.config['holding_cost_rate']
            
            if annual_demand > 0 and h > 0:
                eoq = np.sqrt(2 * annual_demand * F / h)
            else:
                eoq = 0
            
            # Get safety stock from SKU data if available, otherwise calculate
            safety_stock = 0
            safety_stock_source = "calculated"
            
            # Check if safety stock is available in SKU data
            sku_row = self.sku_df[self.sku_df['item_id'] == item_id].iloc[0]
            safety_stock_columns = ['safety_stock', 'safety_stock_qty', 'min_stock', 'buffer_stock']
            for col in safety_stock_columns:
                if col in sku_row.index and pd.notnull(sku_row[col]):
                    safety_stock = sku_row[col]
                    safety_stock_source = f"data ({col})"
                    break
            
            # If no safety stock data, calculate a reasonable amount
            if safety_stock == 0:
                safety_stock = self.config['safety_stock_days'] * avg_daily_demand
                safety_stock_source = f"calculated ({self.config['safety_stock_days']} days × {avg_daily_demand:.2f} avg demand)"
            
            self.eoq_params[item_id] = {
                'eoq': eoq,
                'reorder_point': safety_stock,
                'avg_daily_demand': avg_daily_demand,
                'safety_stock_source': safety_stock_source
            }
            
            # Log significant items
            if annual_demand > 0 and eoq > 0:
                print(f"   - {item_id}: daily_demand={avg_daily_demand:.2f}, "
                      f"annual_demand={annual_demand:.0f}, EOQ={eoq:.2f}, "
                      f"safety_stock={safety_stock:.2f} ({safety_stock_source})")
        
        print(f"\nEOQ Summary:")
        print(f"   - Items with demand: {items_with_demand}/{len(self.sku_df)}")
        print(f"   - Total annual demand: {total_annual_demand:.0f} units")
        print(f"   - Average annual demand per item: {total_annual_demand/items_with_demand:.0f} units")
    
    def initialize_inventory(self, initial_inventory: Dict[str, float]):
        """Initialize starting inventory levels."""
        self.inventory_positions = initial_inventory.copy()
        self.on_order = {item_id: 0 for item_id in self.sku_df['item_id']}
        
        print(f"\nEOQ Policy initialized with inventory:")
        total_inventory = sum(initial_inventory.values())
        print(f"   - Total initial inventory: {total_inventory:.2f} units")
        print(f"   - Items with inventory: {len([v for v in initial_inventory.values() if v > 0])}")
    
    def generate_orders(self, current_inventory: Dict[str, float], day: int) -> List[Dict]:
        """Generate orders based on EOQ policy."""
        orders = []
        
        print(f"\nEOQ Order Generation (Day {day})")
        print(f"   - Checking {len(current_inventory)} items for reorder...")
        
        items_checked = 0
        items_ordered = 0
        total_order_value = 0
        
        for item_id, on_hand in current_inventory.items():
            items_checked += 1
            
            # Ensure on_order is initialized for this item
            if item_id not in self.on_order:
                self.on_order[item_id] = 0
                print(f"      Warning: {item_id} not in on_order, initializing to 0")
            
            # Ensure item is in EOQ params
            if item_id not in self.eoq_params:
                print(f"      Error: {item_id} not found in EOQ params, skipping")
                continue
            
            # Calculate inventory position (on-hand + on-order)
            inventory_position = on_hand + self.on_order[item_id]
            
            params = self.eoq_params[item_id]
            
            # Check if we need to reorder
            if inventory_position < params['reorder_point']:
                order_quantity = params['eoq']
                
                if order_quantity > 0:
                    # Calculate order value
                    sku = self.sku_df[self.sku_df['item_id'] == item_id].iloc[0]
                    order_value = order_quantity * sku['purchasing_price']
                    total_order_value += order_value
                    
                    orders.append({
                        'item_id': item_id,
                        'quantity': order_quantity,
                        'order_day': day,
                        'delivery_day': day + self.config['lead_time_days']
                    })
                    
                    # Update on-order quantity
                    self.on_order[item_id] += order_quantity
                    items_ordered += 1
                    
                    print(f"      Order {item_id}: {order_quantity:.2f} units "
                          f"(on_hand={on_hand:.2f}, on_order={self.on_order[item_id]:.2f}, "
                          f"reorder_point={params['reorder_point']:.2f}, value=${order_value:.2f})")
        
        if items_ordered > 0:
            print(f"   - Generated {items_ordered} orders (total value: ${total_order_value:.2f})")
        else:
            print(f"   - No orders needed (all items above reorder points)")
        
        return orders
    
    def update_on_order(self, item_id: str, delivered_quantity: float):
        """Update on-order quantities when deliveries arrive."""
        old_on_order = self.on_order.get(item_id, 0)
        self.on_order[item_id] = max(0, old_on_order - delivered_quantity)
        
        if delivered_quantity > 0:
            print(f"      EOQ: Updated on_order for {item_id}: "
                  f"{old_on_order:.2f} -> {self.on_order[item_id]:.2f} "
                  f"(delivered: {delivered_quantity:.2f})")