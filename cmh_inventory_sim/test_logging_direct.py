#!/usr/bin/env python3
"""
Test script to directly test the logging functionality.
"""

import sys
import pandas as pd
import numpy as np
from pathlib import Path
import os
from datetime import datetime

# Add the project root to the path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from cmh_inventory_sim.models.mip_model import MIPModel
import yaml

def test_logging_functionality():
    """Test the logging functionality directly."""
    print("=" * 80)
    print("TESTING LOGGING FUNCTIONALITY DIRECTLY")
    print("=" * 80)
    
    # Load configuration
    with open("config.yaml", 'r') as f:
        config = yaml.safe_load(f)
    
    # Create a mock MIP model instance
    mip_model = MIPModel(config)
    
    # Create mock data
    sku_df = pd.DataFrame({
        'item_id': ['ITEM001', 'ITEM002', 'ITEM003'],
        'purchasing_price': [10.0, 20.0, 30.0],
        'holding_cost': [1.0, 2.0, 3.0],
        'volume': [100.0, 200.0, 300.0],
        'safety_stock': [50.0, 100.0, 150.0]
    })
    
    demand_forecast = pd.DataFrame({
        1: [10.0, 20.0, 30.0],
        2: [15.0, 25.0, 35.0],
        3: [12.0, 22.0, 32.0]
    }, index=['ITEM001', 'ITEM002', 'ITEM003'])
    
    initial_inventory = {
        'ITEM001': 100.0,
        'ITEM002': 200.0,
        'ITEM003': 300.0
    }
    
    current_day = 1
    
    # Test the logging method directly
    print(f"\nTesting _log_failed_constraints method directly...")
    
    try:
        # Create a mock Gurobi model (this will fail, but we just want to test the logging)
        import gurobipy as gp
        from gurobipy import GRB
        
        # Create a simple model that will be infeasible
        model = gp.Model("test_model")
        model.setParam('TimeLimit', 5)
        
        # Add some variables
        x = model.addVar(name="x", lb=0)
        y = model.addVar(name="y", lb=0)
        
        # Add constraints that make it infeasible
        model.addConstr(x + y >= 10, name="constraint1")
        model.addConstr(x <= 5, name="constraint2")
        model.addConstr(y <= 5, name="constraint3")
        model.addConstr(x + y <= 5, name="constraint4")  # This makes it infeasible
        
        # Set objective
        model.setObjective(x + y, GRB.MINIMIZE)
        
        # Optimize
        model.optimize()
        
        print(f"Model status: {model.Status}")
        print(f"Status name: {mip_model._get_status_name(model.Status)}")
        
        if model.Status == GRB.INFEASIBLE:
            print(f"Model is infeasible - testing IIS computation...")
            
            # Compute IIS
            model.computeIIS()
            
            print(f"IIS computation completed")
            print(f"Number of constraints in IIS: {sum(1 for c in model.getConstrs() if c.IISConstr)}")
            
            # Test the logging method
            print(f"\nCalling _log_failed_constraints method...")
            mip_model._log_failed_constraints(model, sku_df, demand_forecast, initial_inventory, current_day)
            
            print(f"Logging method completed successfully")
            
        else:
            print(f"Model is not infeasible (status: {model.Status})")
            
    except Exception as e:
        print(f"Error testing logging: {e}")
        import traceback
        traceback.print_exc()

def test_file_creation():
    """Test basic file creation in the sim_logs directory."""
    print(f"\n" + "=" * 80)
    print("TESTING BASIC FILE CREATION")
    print("=" * 80)
    
    # Test creating the sim_logs directory
    log_dir = "sim_logs"
    print(f"Testing directory creation: {log_dir}")
    
    if not os.path.exists(log_dir):
        os.makedirs(log_dir)
        print(f"Created directory: {log_dir}")
    else:
        print(f"Directory already exists: {log_dir}")
    
    # Test creating a log file
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    test_filename = f"{log_dir}/test_log_{timestamp}.log"
    
    print(f"Testing file creation: {test_filename}")
    
    try:
        with open(test_filename, 'w') as f:
            f.write("Test log file\n")
            f.write(f"Created at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write("This is a test to verify file creation works.\n")
        
        print(f"Successfully created test file: {test_filename}")
        
        # Check if file exists
        if os.path.exists(test_filename):
            print(f"File exists and has size: {os.path.getsize(test_filename)} bytes")
        else:
            print(f"ERROR: File was not created!")
            
    except Exception as e:
        print(f"Error creating test file: {e}")
        import traceback
        traceback.print_exc()

def main():
    """Run logging tests."""
    print("LOGGING FUNCTIONALITY TEST")
    print("=" * 80)
    
    # Test 1: Basic file creation
    test_file_creation()
    
    # Test 2: Direct logging method test
    test_logging_functionality()
    
    print(f"\n{'='*80}")
    print("LOGGING TEST COMPLETE")
    print(f"{'='*80}")
    print("Check the sim_logs directory for test files")

if __name__ == "__main__":
    main() 