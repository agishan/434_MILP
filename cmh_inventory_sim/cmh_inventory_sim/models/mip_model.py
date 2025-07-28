import gurobipy as gp
from gurobipy import GRB
import numpy as np
import pandas as pd
from typing import Dict, List, Tuple

class MIPModel:
    def __init__(self, config: dict):
        self.config = config
        self.horizon = config['mip_horizon']
        print(f"MIP Model initialized with horizon: {self.horizon} periods")
        
    def solve(self, 
              sku_df: pd.DataFrame, 
              demand_forecast: pd.DataFrame,
              initial_inventory: Dict[str, float],
              current_day: int) -> Dict:
        """
        Solve the MIP model for the rolling horizon.
        
        Returns:
            Dictionary with optimal orders for the current period
        """
        print(f"\nStarting MIP solve for day {current_day}")
        print(f"   - Number of SKUs: {len(sku_df)}")
        print(f"   - Demand forecast shape: {demand_forecast.shape}")
        print(f"   - Initial inventory items: {len(initial_inventory)}")
        
        # Create model
        print(f"\nCreating Gurobi model...")
        model = gp.Model("CMH_Inventory_MIP")
        model.setParam('TimeLimit', self.config['mip_time_limit'])
        model.setParam('MIPGap', self.config['mip_gap'])
        print(f"   - Time limit: {self.config['mip_time_limit']} seconds")
        print(f"   - MIP gap tolerance: {self.config['mip_gap']}")
        
        # Sets
        items = list(sku_df['item_id'])
        # Get available periods from demand forecast columns
        available_periods = list(demand_forecast.columns)
        periods = [p for p in available_periods if p >= current_day and p < current_day + self.horizon]
        print(f"\nModel sets:")
        print(f"   - Items: {len(items)} SKUs")
        print(f"   - Periods: {len(periods)} (from day {min(periods) if periods else 'N/A'} to {max(periods) if periods else 'N/A'})")
        
        # Parameters
        F = self.config['ordering_cost_F']
        T = self.config['transport_cost_T']
        U = self.config['pallet_capacity_U']
        print(f"\nCost parameters:")
        print(f"   - Fixed ordering cost (F): ${F}")
        print(f"   - Transport cost (T): ${T}")
        print(f"   - Pallet capacity (U): {U}")
        
        # Decision variables
        print(f"\nCreating decision variables...")
        Q = {}  # Order quantities
        X = {}  # Binary: 1 if ordering item i in period j
        I = {}  # Inventory levels
        Z = {}  # Binary: 1 if shipping in period j
        
        var_count = 0
        for i in items:
            for j in periods:
                Q[i,j] = model.addVar(lb=0, name=f"Q_{i}_{j}")
                X[i,j] = model.addVar(vtype=GRB.BINARY, name=f"X_{i}_{j}")
                I[i,j] = model.addVar(lb=0, name=f"I_{i}_{j}")
                var_count += 3
        
        for j in periods:
            Z[j] = model.addVar(vtype=GRB.BINARY, name=f"Z_{j}")
            var_count += 1
        
        print(f"   - Created {var_count} variables total")
        print(f"   - Order quantities (Q): {len(items) * len(periods)} variables")
        print(f"   - Order indicators (X): {len(items) * len(periods)} variables")
        print(f"   - Inventory levels (I): {len(items) * len(periods)} variables")
        print(f"   - Shipping indicators (Z): {len(periods)} variables")
        
        # Objective function
        print(f"\nBuilding objective function...")
        obj = 0
        
        for i in items:
            sku = sku_df[sku_df['item_id'] == i].iloc[0]
            C_i = sku['purchasing_price']
            h_i = sku['holding_cost']
            
            for j in periods:
                # Purchasing cost
                obj += C_i * Q[i,j]
                # Ordering cost
                obj += F * X[i,j]
                # Holding cost
                obj += h_i * I[i,j]
        
        # Transport cost
        for j in periods:
            obj += T * Z[j]
        
        model.setObjective(obj, GRB.MINIMIZE)
        print(f"   - Objective function created (minimization)")
        
        # Constraints
        print(f"\nBuilding constraints...")
        constraint_count = 0
        
        for i in items:
            sku = sku_df[sku_df['item_id'] == i].iloc[0]
            V_i = sku['volume']
            
            for j in periods:
                # Get demand from wide format DataFrame
                demand = 0
                if i in demand_forecast.index and j in demand_forecast.columns:
                    demand_val = demand_forecast.loc[i, j]
                    # Ensure demand is numeric
                    try:
                        demand = float(demand_val) if pd.notnull(demand_val) else 0
                    except (ValueError, TypeError):
                        demand = 0
                
                # Inventory balance
                if j == current_day:
                    model.addConstr(I[i,j] == initial_inventory.get(i, 0) + Q[i,j] - demand, 
                                   name=f"inventory_balance_{i}_{j}")
                else:
                    model.addConstr(I[i,j] == I[i,j-1] + Q[i,j] - demand, 
                                   name=f"inventory_balance_{i}_{j}")
                constraint_count += 1
                
                # Safety stock constraint - use safety stock from SKU data like EOQ policy
                safety_stock = 0
                safety_stock_source = "calculated"
                
                # Check if safety stock is available in SKU data
                sku_row = sku_df[sku_df['item_id'] == i].iloc[0]
                safety_stock_columns = ['safety_stock', 'safety_stock_qty', 'min_stock', 'buffer_stock']
                for col in safety_stock_columns:
                    if col in sku_df.columns and pd.notnull(sku_row[col]):
                        safety_stock = sku_row[col]
                        safety_stock_source = f"data ({col})"
                        break
                
                # If no safety stock data, calculate a reasonable amount
                if safety_stock == 0:
                    avg_demand = 0
                    if i in demand_forecast.index:
                        try:
                            avg_demand = demand_forecast.loc[i].astype(float).mean()
                        except (ValueError, TypeError):
                            avg_demand = 0
                    safety_stock = self.config['safety_stock_days'] * avg_demand
                    safety_stock_source = f"calculated ({self.config['safety_stock_days']} days × {avg_demand:.2f} avg demand)"
                
                # Apply safety stock constraint
                if safety_stock > 0:
                    model.addConstr(I[i,j] >= safety_stock, 
                                   name=f"safety_stock_{i}_{j}")
                    constraint_count += 1
                
                # Ordering logic
                M = 10000  # Big M
                model.addConstr(Q[i,j] <= M * X[i,j], 
                               name=f"ordering_logic_{i}_{j}")
                constraint_count += 1
                
                # Volume constraint (relaxed)
                model.addConstr(Q[i,j] * V_i <= U * 10, 
                               name=f"volume_{i}_{j}")  # Allow 10x pallet capacity
                constraint_count += 1
        
        # Pallet usage constraint
        for j in periods:
            total_volume = gp.quicksum(Q[i,j] * sku_df[sku_df['item_id'] == i].iloc[0]['volume'] 
                                     for i in items)
            model.addConstr(total_volume <= U * len(items) * Z[j], 
                           name=f"pallet_usage_{j}")
            constraint_count += 1
        
        print(f"   - Created {constraint_count} constraints total")
        print(f"   - Inventory balance constraints: {len(items) * len(periods)}")
        print(f"   - Safety stock constraints: {len(items) * len(periods)}")
        print(f"   - Ordering logic constraints: {len(items) * len(periods)}")
        print(f"   - Volume constraints: {len(items) * len(periods)}")
        print(f"   - Pallet usage constraints: {len(periods)}")
        
        # Solve
        print(f"\nStarting optimization...")
        print(f"   - Model statistics: {model.NumVars} variables, {model.NumConstrs} constraints")
        
        model.optimize()
        
        print(f"\nOptimization completed!")
        print(f"   - Status: {model.Status} ({self._get_status_name(model.Status)})")
        print(f"   - Runtime: {model.Runtime:.2f} seconds")
        
        if hasattr(model, 'ObjVal'):
            print(f"   - Objective value: ${model.ObjVal:.2f}")
        if hasattr(model, 'MIPGap'):
            print(f"   - MIP gap: {model.MIPGap:.4f}")
        
        if model.Status == GRB.OPTIMAL or model.Status == GRB.TIME_LIMIT:
            # Extract orders for current period only
            print(f"\nExtracting orders for current period (day {current_day})...")
            orders = []
            total_order_value = 0
            
            for i in items:
                if current_day in periods:
                    quantity = Q[i,current_day].X
                    if quantity > 0:
                        sku = sku_df[sku_df['item_id'] == i].iloc[0]
                        order_value = quantity * sku['purchasing_price']
                        total_order_value += order_value
                        
                        orders.append({
                            'item_id': i,
                            'quantity': quantity,
                            'order_day': current_day,
                            'delivery_day': current_day + self.config['lead_time_days']
                        })
                        
                        print(f"   - Order {i}: {quantity:.2f} units (${order_value:.2f})")
            
            print(f"   - Total orders: {len(orders)} items")
            print(f"   - Total order value: ${total_order_value:.2f}")
            
            return {
                'orders': orders,
                'objective_value': model.ObjVal,
                'runtime': model.Runtime,
                'gap': model.MIPGap if hasattr(model, 'MIPGap') else 0
            }
        else:
            print(f"\nMIP model failed!")
            print(f"   - Status: {model.Status} ({self._get_status_name(model.Status)})")
            
            # Debug infeasibility
            if model.Status == GRB.INFEASIBLE:
                print(f"\n🔍 DEBUGGING INFEASIBILITY:")
                print(f"   - Computing IIS (Irreducible Infeasible Subsystem)...")
                
                try:
                    # Compute IIS to identify problematic constraints
                    model.computeIIS()
                    
                    print(f"   - IIS Analysis:")
                    print(f"      - Total constraints in model: {model.NumConstrs}")
                    
                    # Count constraints by type
                    safety_stock_count = 0
                    inventory_balance_count = 0
                    volume_count = 0
                    pallet_count = 0
                    ordering_count = 0
                    
                    for constr in model.getConstrs():
                        if constr.IISConstr:
                            constr_name = constr.ConstrName
                            if 'safety' in constr_name.lower():
                                safety_stock_count += 1
                            elif 'inventory' in constr_name.lower() or 'balance' in constr_name.lower():
                                inventory_balance_count += 1
                            elif 'volume' in constr_name.lower():
                                volume_count += 1
                            elif 'pallet' in constr_name.lower():
                                pallet_count += 1
                            elif 'ordering' in constr_name.lower():
                                ordering_count += 1
                    
                    print(f"      - Safety stock constraints in IIS: {safety_stock_count}")
                    print(f"      - Inventory balance constraints in IIS: {inventory_balance_count}")
                    print(f"      - Volume constraints in IIS: {volume_count}")
                    print(f"      - Pallet constraints in IIS: {pallet_count}")
                    print(f"      - Ordering logic constraints in IIS: {ordering_count}")
                    
                    # Log all failed constraints to file
                    self._log_failed_constraints(model, sku_df, demand_forecast, initial_inventory, current_day)
                    
                    # Show some specific problematic constraints
                    print(f"\n   - Sample problematic constraints:")
                    count = 0
                    for constr in model.getConstrs():
                        if constr.IISConstr and count < 5:
                            print(f"      - {constr.ConstrName}: {constr}")
                            count += 1
                    
                    # Analyze specific problematic items
                    print(f"\n   - Analyzing problematic items:")
                    problematic_items = set()
                    for constr in model.getConstrs():
                        if constr.IISConstr:
                            constr_name = constr.ConstrName
                            # Extract item_id from constraint name (e.g., "inventory_balance_ITEM00135_3")
                            if '_' in constr_name:
                                parts = constr_name.split('_')
                                if len(parts) >= 3:
                                    item_id = parts[2]  # Get the item_id part
                                    problematic_items.add(item_id)
                    
                    # Show details for first few problematic items
                    print(f"      - Found {len(problematic_items)} problematic items")
                    for i, item_id in enumerate(list(problematic_items)[:3]):
                        if item_id in sku_df['item_id'].values:
                            sku = sku_df[sku_df['item_id'] == item_id].iloc[0]
                            initial_inv = initial_inventory.get(item_id, 0)
                            demand_forecast_row = demand_forecast.loc[item_id] if item_id in demand_forecast.index else None
                            
                            print(f"      - Item {item_id}:")
                            print(f"         - Initial inventory: {initial_inv:.2f}")
                            print(f"         - Volume per unit: {sku['volume']:.2f}")
                            print(f"         - Purchasing price: ${sku['purchasing_price']:.2f}")
                            print(f"         - Holding cost: ${sku['holding_cost']:.2f}")
                            
                            if demand_forecast_row is not None:
                                try:
                                    avg_demand = demand_forecast_row.astype(float).mean()
                                    max_demand = demand_forecast_row.astype(float).max()
                                except (ValueError, TypeError):
                                    avg_demand = 0
                                    max_demand = 0
                                print(f"         - Avg demand: {avg_demand:.2f}")
                                print(f"         - Max demand: {max_demand:.2f}")
                                
                                # Check safety stock calculation - use safety stock from SKU data like EOQ policy
                                safety_stock = 0
                                safety_stock_source = "calculated"
                                
                                # Check if safety stock is available in SKU data
                                safety_stock_columns = ['safety_stock', 'safety_stock_qty', 'min_stock', 'buffer_stock']
                                for col in safety_stock_columns:
                                    if col in sku_df.columns and pd.notnull(sku[col]):
                                        safety_stock = sku[col]
                                        safety_stock_source = f"data ({col})"
                                        break
                                
                                # If no safety stock data, calculate a reasonable amount
                                if safety_stock == 0:
                                    safety_stock = self.config['safety_stock_days'] * avg_demand
                                    safety_stock_source = f"calculated ({self.config['safety_stock_days']} days × {avg_demand:.2f} avg demand)"
                                
                                print(f"         - Required safety stock: {safety_stock:.2f} ({safety_stock_source})")
                                print(f"         - Can meet safety stock: {initial_inv >= safety_stock}")
                                
                                # Check volume constraints
                                max_order_volume = (sku['volume'] * max_demand * 10)  # 10x pallet capacity
                                print(f"         - Max order volume: {max_order_volume:.2f}")
                                print(f"         - Pallet capacity: {self.config['pallet_capacity_U']}")
                                print(f"         - Volume constraint OK: {max_order_volume <= self.config['pallet_capacity_U'] * 10}")
                    
                except Exception as e:
                    print(f"   - IIS computation failed: {e}")
                    
                # Additional data validation
                print(f"\n   - Data validation:")
                print(f"      - SKU data shape: {sku_df.shape}")
                print(f"      - Demand forecast shape: {demand_forecast.shape}")
                print(f"      - Initial inventory items: {len(initial_inventory)}")
                
                # Check for data issues
                zero_volume_items = sku_df[sku_df['volume'] <= 0]['item_id'].tolist()
                if zero_volume_items:
                    print(f"      - WARNING: {len(zero_volume_items)} items with zero/negative volume")
                
                zero_price_items = sku_df[sku_df['purchasing_price'] <= 0]['item_id'].tolist()
                if zero_price_items:
                    print(f"      - WARNING: {len(zero_price_items)} items with zero/negative price")
                
                negative_inventory = {k: v for k, v in initial_inventory.items() if v < 0}
                if negative_inventory:
                    print(f"      - WARNING: {len(negative_inventory)} items with negative initial inventory")
                
                # Log failed constraints before raising exception
                print(f"\n   - Logging failed constraints...")
                self._log_failed_constraints(model, sku_df, demand_forecast, initial_inventory, current_day)
                
                # Try constraint relaxation to identify the problem
                print(f"\n   - Constraint relaxation analysis:")
                self._analyze_constraint_relaxation(sku_df, demand_forecast, initial_inventory, current_day)
            
            raise ValueError(f"MIP model failed with status {model.Status}")
    
    def _analyze_constraint_relaxation(self, sku_df, demand_forecast, initial_inventory, current_day):
        """Try relaxing different constraint types to identify the problem."""
        print(f"      - Testing constraint relaxation...")
        
        # Test 1: Relax safety stock constraints
        try:
            print(f"      - Test 1: Relaxing safety stock constraints...")
            relaxed_model = self._create_relaxed_model(sku_df, demand_forecast, initial_inventory, current_day, 
                                                     relax_safety_stock=True)
            relaxed_model.optimize()
            if relaxed_model.Status == GRB.OPTIMAL:
                print(f"         - SUCCESS: Model becomes feasible when safety stock constraints are relaxed")
                return
        except Exception as e:
            print(f"         - FAILED: {e}")
        
        # Test 2: Relax volume constraints
        try:
            print(f"      - Test 2: Relaxing volume constraints...")
            relaxed_model = self._create_relaxed_model(sku_df, demand_forecast, initial_inventory, current_day, 
                                                     relax_volume=True)
            relaxed_model.optimize()
            if relaxed_model.Status == GRB.OPTIMAL:
                print(f"         - SUCCESS: Model becomes feasible when volume constraints are relaxed")
                return
        except Exception as e:
            print(f"         - FAILED: {e}")
        
        # Test 3: Relax pallet constraints
        try:
            print(f"      - Test 3: Relaxing pallet constraints...")
            relaxed_model = self._create_relaxed_model(sku_df, demand_forecast, initial_inventory, current_day, 
                                                     relax_pallet=True)
            relaxed_model.optimize()
            if relaxed_model.Status == GRB.OPTIMAL:
                print(f"         - SUCCESS: Model becomes feasible when pallet constraints are relaxed")
                return
        except Exception as e:
            print(f"         - FAILED: {e}")
        
        print(f"      - All constraint relaxation tests failed - model may have fundamental infeasibility")
    
    def _create_relaxed_model(self, sku_df, demand_forecast, initial_inventory, current_day, 
                            relax_safety_stock=False, relax_volume=False, relax_pallet=False):
        """Create a model with relaxed constraints for debugging."""
        # This is a simplified version of the main solve method with relaxation options
        model = gp.Model("CMH_Inventory_MIP_Relaxed")
        model.setParam('TimeLimit', 60)  # Shorter time limit for debugging
        
        # Sets
        items = list(sku_df['item_id'])
        available_periods = list(demand_forecast.columns)
        periods = [p for p in available_periods if p >= current_day and p < current_day + self.horizon]
        
        # Parameters
        F = self.config['ordering_cost_F']
        T = self.config['transport_cost_T']
        U = self.config['pallet_capacity_U']
        
        # Decision variables (simplified)
        Q = {}
        I = {}
        
        for i in items:
            for j in periods:
                Q[i,j] = model.addVar(lb=0, name=f"Q_{i}_{j}")
                I[i,j] = model.addVar(lb=0, name=f"I_{i}_{j}")
        
        # Objective function (simplified)
        obj = 0
        for i in items:
            sku = sku_df[sku_df['item_id'] == i].iloc[0]
            C_i = sku['purchasing_price']
            h_i = sku['holding_cost']
            
            for j in periods:
                obj += C_i * Q[i,j]
                obj += h_i * I[i,j]
        
        model.setObjective(obj, GRB.MINIMIZE)
        
        # Constraints (with relaxation options)
        for i in items:
            sku = sku_df[sku_df['item_id'] == i].iloc[0]
            V_i = sku['volume']
            
            for j in periods:
                demand = 0
                if i in demand_forecast.index and j in demand_forecast.columns:
                    demand_val = demand_forecast.loc[i, j]
                    # Ensure demand is numeric
                    try:
                        demand = float(demand_val) if pd.notnull(demand_val) else 0
                    except (ValueError, TypeError):
                        demand = 0
                
                # Inventory balance (always included)
                if j == current_day:
                    model.addConstr(I[i,j] == initial_inventory.get(i, 0) + Q[i,j] - demand, 
                                   name=f"inventory_balance_{i}_{j}")
                else:
                    model.addConstr(I[i,j] == I[i,j-1] + Q[i,j] - demand, 
                                   name=f"inventory_balance_{i}_{j}")
                
                # Safety stock constraint (relaxable) - use safety stock from SKU data like EOQ policy
                if not relax_safety_stock:
                    safety_stock = 0
                    
                    # Check if safety stock is available in SKU data
                    sku_row = sku_df[sku_df['item_id'] == i].iloc[0]
                    safety_stock_columns = ['safety_stock', 'safety_stock_qty', 'min_stock', 'buffer_stock']
                    for col in safety_stock_columns:
                        if col in sku_df.columns and pd.notnull(sku_row[col]):
                            safety_stock = sku_row[col]
                            break
                    
                    # If no safety stock data, calculate a reasonable amount
                    if safety_stock == 0:
                        avg_demand = 0
                        if i in demand_forecast.index:
                            try:
                                avg_demand = demand_forecast.loc[i].astype(float).mean()
                            except (ValueError, TypeError):
                                avg_demand = 0
                        safety_stock = self.config['safety_stock_days'] * avg_demand
                    
                    # Apply safety stock constraint
                    if safety_stock > 0:
                        model.addConstr(I[i,j] >= safety_stock, name=f"safety_stock_{i}_{j}")
                
                # Volume constraint (relaxable)
                if not relax_volume:
                    model.addConstr(Q[i,j] * V_i <= U * 10, name=f"volume_{i}_{j}")
        
        # Pallet usage constraint (relaxable)
        if not relax_pallet:
            for j in periods:
                total_volume = gp.quicksum(Q[i,j] * sku_df[sku_df['item_id'] == i].iloc[0]['volume'] 
                                         for i in items)
                model.addConstr(total_volume <= U * len(items), name=f"pallet_usage_{j}")
        
        return model
    
    def _log_failed_constraints(self, model, sku_df, demand_forecast, initial_inventory, current_day):
        """Log all failed constraints to a file for detailed analysis."""
        import os
        from datetime import datetime
        
        # Create logs directory if it doesn't exist
        log_dir = "sim_logs"
        if not os.path.exists(log_dir):
            os.makedirs(log_dir)
        
        # Create log filename with timestamp
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        log_filename = f"{log_dir}/failed_constraints_{timestamp}.log"
        
        with open(log_filename, 'w') as log_file:
            log_file.write(f"MIP MODEL FAILED CONSTRAINTS LOG\n")
            log_file.write(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            log_file.write(f"Current day: {current_day}\n")
            log_file.write(f"Model status: {model.Status} ({self._get_status_name(model.Status)})\n")
            log_file.write(f"Total constraints in model: {model.NumConstrs}\n")
            log_file.write(f"Total variables in model: {model.NumVars}\n")
            log_file.write("=" * 80 + "\n\n")
            
            # Log input data
            log_file.write("INPUT DATA SUMMARY\n")
            log_file.write("-" * 40 + "\n")
            log_file.write(f"SKU Data:\n")
            log_file.write(f"  - Total SKUs: {len(sku_df)}\n")
            log_file.write(f"  - Columns: {list(sku_df.columns)}\n")
            log_file.write(f"  - Volume range: {sku_df['volume'].min():.2f} to {sku_df['volume'].max():.2f}\n")
            log_file.write(f"  - Price range: ${sku_df['purchasing_price'].min():.2f} to ${sku_df['purchasing_price'].max():.2f}\n")
            log_file.write(f"  - Holding cost range: ${sku_df['holding_cost'].min():.2f} to ${sku_df['holding_cost'].max():.2f}\n")
            
            # Safety stock statistics
            if 'safety_stock' in sku_df.columns:
                safety_stock_stats = sku_df['safety_stock'].describe()
                log_file.write(f"  - Safety stock statistics:\n")
                log_file.write(f"    * Mean: {safety_stock_stats['mean']:.2f}\n")
                log_file.write(f"    * Std: {safety_stock_stats['std']:.2f}\n")
                log_file.write(f"    * Min: {safety_stock_stats['min']:.2f}\n")
                log_file.write(f"    * Max: {safety_stock_stats['max']:.2f}\n")
                log_file.write(f"    * Non-null count: {safety_stock_stats['count']:.0f}\n")
            
            log_file.write(f"\nDemand Forecast:\n")
            log_file.write(f"  - Shape: {demand_forecast.shape}\n")
            log_file.write(f"  - Periods: {list(demand_forecast.columns)}\n")
            log_file.write(f"  - Items: {list(demand_forecast.index)}\n")
            log_file.write(f"  - Demand range: {demand_forecast.min().min():.2f} to {demand_forecast.max().max():.2f}\n")
            log_file.write(f"  - Mean demand per item: {demand_forecast.mean().mean():.2f}\n")
            
            log_file.write(f"\nInitial Inventory:\n")
            log_file.write(f"  - Total items: {len(initial_inventory)}\n")
            log_file.write(f"  - Inventory range: {min(initial_inventory.values()):.2f} to {max(initial_inventory.values()):.2f}\n")
            log_file.write(f"  - Mean inventory: {sum(initial_inventory.values()) / len(initial_inventory):.2f}\n")
            log_file.write(f"  - Zero inventory items: {sum(1 for v in initial_inventory.values() if v == 0)}\n")
            log_file.write(f"  - Negative inventory items: {sum(1 for v in initial_inventory.values() if v < 0)}\n")
            
            log_file.write(f"\nModel Configuration:\n")
            for key, value in self.config.items():
                log_file.write(f"  - {key}: {value}\n")
            
            log_file.write("\n" + "=" * 80 + "\n\n")
            
            # Count constraints by type
            constraint_counts = {
                'safety_stock': 0,
                'inventory_balance': 0,
                'volume': 0,
                'pallet': 0,
                'ordering_logic': 0,
                'other': 0
            }
            
            # Collect all failed constraints
            failed_constraints = []
            for constr in model.getConstrs():
                if constr.IISConstr:
                    constr_name = constr.ConstrName
                    constr_type = 'other'
                    
                    if 'safety' in constr_name.lower():
                        constr_type = 'safety_stock'
                        constraint_counts['safety_stock'] += 1
                    elif 'inventory' in constr_name.lower() or 'balance' in constr_name.lower():
                        constr_type = 'inventory_balance'
                        constraint_counts['inventory_balance'] += 1
                    elif 'volume' in constr_name.lower():
                        constr_type = 'volume'
                        constraint_counts['volume'] += 1
                    elif 'pallet' in constr_name.lower():
                        constr_type = 'pallet'
                        constraint_counts['pallet'] += 1
                    elif 'ordering' in constr_name.lower():
                        constr_type = 'ordering_logic'
                        constraint_counts['ordering_logic'] += 1
                    else:
                        constraint_counts['other'] += 1
                    
                    failed_constraints.append({
                        'name': constr_name,
                        'type': constr_type,
                        'constraint': str(constr)
                    })
            
            # Write summary
            log_file.write("FAILED CONSTRAINT SUMMARY\n")
            log_file.write("-" * 40 + "\n")
            for constr_type, count in constraint_counts.items():
                if count > 0:
                    log_file.write(f"{constr_type.replace('_', ' ').title()}: {count}\n")
            log_file.write(f"Total failed constraints: {len(failed_constraints)}\n\n")
            
            # Write all failed constraints
            log_file.write("ALL FAILED CONSTRAINTS\n")
            log_file.write("-" * 40 + "\n")
            for i, failed_constr in enumerate(failed_constraints, 1):
                log_file.write(f"{i:4d}. {failed_constr['name']} ({failed_constr['type']})\n")
                log_file.write(f"     {failed_constr['constraint']}\n\n")
            
            # Analyze problematic items
            log_file.write("PROBLEMATIC ITEMS ANALYSIS\n")
            log_file.write("-" * 40 + "\n")
            
            problematic_items = set()
            for failed_constr in failed_constraints:
                constr_name = failed_constr['name']
                if '_' in constr_name:
                    parts = constr_name.split('_')
                    if len(parts) >= 3:
                        item_id = parts[2]  # Get the item_id part
                        problematic_items.add(item_id)
            
            log_file.write(f"Total problematic items: {len(problematic_items)}\n\n")
            
            # Detailed analysis of each problematic item
            for item_id in sorted(problematic_items):
                 if item_id in sku_df['item_id'].values:
                     sku = sku_df[sku_df['item_id'] == item_id].iloc[0]
                     initial_inv = initial_inventory.get(item_id, 0)
                     demand_forecast_row = demand_forecast.loc[item_id] if item_id in demand_forecast.index else None
                     
                     log_file.write(f"Item: {item_id}\n")
                     log_file.write(f"  - Initial inventory: {initial_inv:.2f}\n")
                     log_file.write(f"  - Volume per unit: {sku['volume']:.2f}\n")
                     log_file.write(f"  - Purchasing price: ${sku['purchasing_price']:.2f}\n")
                     log_file.write(f"  - Holding cost: ${sku['holding_cost']:.2f}\n")
                     
                     # Log all SKU data for this item
                     log_file.write(f"  - All SKU data:\n")
                     for col in sku.index:
                         if pd.notnull(sku[col]):
                             log_file.write(f"    * {col}: {sku[col]}\n")
                     
                     if demand_forecast_row is not None:
                         avg_demand = demand_forecast_row.mean()
                         max_demand = demand_forecast_row.max()
                         min_demand = demand_forecast_row.min()
                         std_demand = demand_forecast_row.std()
                         
                         log_file.write(f"  - Demand forecast statistics:\n")
                         log_file.write(f"    * Mean demand: {avg_demand:.2f}\n")
                         log_file.write(f"    * Max demand: {max_demand:.2f}\n")
                         log_file.write(f"    * Min demand: {min_demand:.2f}\n")
                         log_file.write(f"    * Std demand: {std_demand:.2f}\n")
                         log_file.write(f"    * Demand by period: {dict(demand_forecast_row)}\n")
                         
                         # Safety stock calculation
                         safety_stock = 0
                         safety_stock_source = "calculated"
                         
                         # Check if safety stock is available in SKU data
                         safety_stock_columns = ['safety_stock', 'safety_stock_qty', 'min_stock', 'buffer_stock']
                         for col in safety_stock_columns:
                             if col in sku_df.columns and pd.notnull(sku[col]):
                                 safety_stock = sku[col]
                                 safety_stock_source = f"data ({col})"
                                 break
                         
                         # If no safety stock data, calculate a reasonable amount
                         if safety_stock == 0:
                             safety_stock = self.config['safety_stock_days'] * avg_demand
                             safety_stock_source = f"calculated ({self.config['safety_stock_days']} days × {avg_demand:.2f} avg demand)"
                         
                         log_file.write(f"  - Safety stock analysis:\n")
                         log_file.write(f"    * Required safety stock: {safety_stock:.2f} ({safety_stock_source})\n")
                         log_file.write(f"    * Can meet safety stock: {initial_inv >= safety_stock}\n")
                         log_file.write(f"    * Safety stock gap: {safety_stock - initial_inv:.2f}\n")
                         
                         # Volume constraints analysis
                         max_order_volume = (sku['volume'] * max_demand * 10)  # 10x pallet capacity
                         pallet_capacity = self.config['pallet_capacity_U']
                         volume_ratio = max_order_volume / pallet_capacity
                         
                         log_file.write(f"  - Volume constraint analysis:\n")
                         log_file.write(f"    * Max order volume: {max_order_volume:.2f}\n")
                         log_file.write(f"    * Pallet capacity: {pallet_capacity}\n")
                         log_file.write(f"    * Volume ratio: {volume_ratio:.2f}x pallet capacity\n")
                         log_file.write(f"    * Volume constraint OK: {max_order_volume <= pallet_capacity * 10}\n")
                         
                         # Inventory balance analysis
                         total_demand = demand_forecast_row.sum()
                         log_file.write(f"  - Inventory balance analysis:\n")
                         log_file.write(f"    * Total demand over horizon: {total_demand:.2f}\n")
                         log_file.write(f"    * Net inventory need: {total_demand - initial_inv:.2f}\n")
                         log_file.write(f"    * Required orders: {max(0, total_demand - initial_inv):.2f}\n")
                     
                     log_file.write("\n")
            
            # Model configuration
            log_file.write("MODEL CONFIGURATION\n")
            log_file.write("-" * 40 + "\n")
            for key, value in self.config.items():
                log_file.write(f"{key}: {value}\n")
            
            log_file.write(f"\nLog file: {log_filename}\n")
        
        print(f"   - Detailed constraint failure log saved to: {log_filename}")
    
    def _get_status_name(self, status):
        """Helper method to convert Gurobi status codes to readable names"""
        status_names = {
            GRB.LOADED: "LOADED",
            GRB.OPTIMAL: "OPTIMAL",
            GRB.INFEASIBLE: "INFEASIBLE",
            GRB.INF_OR_UNBD: "INF_OR_UNBD",
            GRB.UNBOUNDED: "UNBOUNDED",
            GRB.CUTOFF: "CUTOFF",
            GRB.ITERATION_LIMIT: "ITERATION_LIMIT",
            GRB.NODE_LIMIT: "NODE_LIMIT",
            GRB.TIME_LIMIT: "TIME_LIMIT",
            GRB.SOLUTION_LIMIT: "SOLUTION_LIMIT",
            GRB.INTERRUPTED: "INTERRUPTED",
            GRB.NUMERIC: "NUMERIC",
            GRB.SUBOPTIMAL: "SUBOPTIMAL",
            GRB.INPROGRESS: "INPROGRESS",
            GRB.USER_OBJ_LIMIT: "USER_OBJ_LIMIT"
        }
        return status_names.get(status, f"UNKNOWN_STATUS_{status}")