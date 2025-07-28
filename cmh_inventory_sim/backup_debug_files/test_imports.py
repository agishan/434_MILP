import sys
from pathlib import Path

def test_imports():
    """Test if all required modules can be imported."""
    print("Testing imports...")
    
    # Add the current directory to Python path
    script_dir = Path(__file__).parent.absolute()
    sys.path.insert(0, str(script_dir))
    
    try:
        print("Testing cmh_inventory_sim.load_data...")
        from cmh_inventory_sim.load_data import load_data
        print("✓ load_data imported successfully")
        
        print("Testing cmh_inventory_sim.policies.eoq_policy...")
        from cmh_inventory_sim.policies.eoq_policy import EOQPolicy
        print("✓ EOQPolicy imported successfully")
        
        print("Testing cmh_inventory_sim.models.mip_model...")
        from cmh_inventory_sim.models.mip_model import MIPModel
        print("✓ MIPModel imported successfully")
        
        print("Testing cmh_inventory_sim.simulation.engine...")
        from cmh_inventory_sim.simulation.engine import SimulationEngine
        print("✓ SimulationEngine imported successfully")
        
        print("Testing scenarios.scenario_manager...")
        from scenarios.scenario_manager import ScenarioManager
        print("✓ ScenarioManager imported successfully")
        
        print("\nAll imports successful!")
        
        # Test loading data
        print("\nTesting data loading...")
        sku_df, demand_df, J, items = load_data()
        print(f"✓ Data loaded: {len(items)} items, {J} periods")
        
        # Test loading config
        print("\nTesting config loading...")
        import yaml
        with open('config.yaml', 'r') as f:
            config = yaml.safe_load(f)
        print(f"✓ Config loaded: {len(config)} parameters")
        
        print("\nAll tests passed!")
        
    except Exception as e:
        print(f"✗ Import failed: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    test_imports() 