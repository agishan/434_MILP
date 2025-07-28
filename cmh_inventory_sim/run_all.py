import subprocess
import sys
import os
from pathlib import Path
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def run_command(command: str, description: str):
    """Run a shell command and handle errors."""
    print(f"\n{description}")
    print(f"   Command: {command}")
    
    logger.info(f"Running: {description}")
    
    # Run with real-time output instead of capturing
    try:
        result = subprocess.run(command, shell=True, check=True)
        print(f"Completed: {description}")
        logger.info(f"Completed: {description}")
    except subprocess.CalledProcessError as e:
        print(f"Failed: {description}")
        print(f"   Error: Return code {e.returncode}")
        logger.error(f"Failed: {description}")
        logger.error(f"Error: Return code {e.returncode}")
        sys.exit(1)
    except Exception as e:
        print(f"Failed: {description}")
        print(f"   Error: {e}")
        logger.error(f"Failed: {description}")
        logger.error(f"Error: {e}")
        sys.exit(1)

def main():
    """Run the complete simulation pipeline."""
    
    print(f"\nCMH Inventory Simulation Pipeline")
    print(f"{'='*50}")
    
    # Get the directory where this script is located
    script_dir = Path(__file__).parent.absolute()
    print(f"Working directory: {script_dir}")
    
    # Check if data files exist
    print(f"\nChecking data files...")
    data_path = script_dir / "data"
    
    sku_file = data_path / "sku_data.csv"
    demand_file = data_path / "demand_data.csv"
    
    if not sku_file.exists():
        print(f"Missing: {sku_file}")
        logger.error("Missing data/sku_data.csv")
        sys.exit(1)
    else:
        print(f"Found: {sku_file}")
    
    if not demand_file.exists():
        print(f"Missing: {demand_file}")
        logger.error("Missing data/demand_data.csv")
        sys.exit(1)
    else:
        print(f"Found: {demand_file}")
    
    # Create output directories
    print(f"\nCreating output directories...")
    results_dir = script_dir / "results"
    logs_dir = script_dir / "sim_logs"
    
    results_dir.mkdir(exist_ok=True)
    logs_dir.mkdir(exist_ok=True)
    
    print(f"Created: {results_dir}")
    print(f"Created: {logs_dir}")
    
    # Change to the script directory for running commands
    original_cwd = Path.cwd()
    os.chdir(script_dir)
    print(f"Changed to directory: {script_dir}")
    
    try:
        # Run simulation scenarios
        print(f"\nStarting simulation pipeline...")
        run_command(
            "python scripts/run_scenarios.py",
            "Running all simulation scenarios"
        )
        
        # Check if results were generated
        results_file = results_dir / "kpi_table.csv"
        if results_file.exists():
            print(f"Results generated: {results_file}")
        else:
            print(f"Warning: Expected results file not found: {results_file}")
        
        # Generate analysis notebook
        print(f"\nGenerating analysis and visualizations...")
        run_command(
            "jupyter nbconvert --to notebook --execute analysis/plot_kpis.ipynb",
            "Generating analysis plots and dashboard"
        )
        
        # Check if analysis was generated
        analysis_file = results_dir / "plot_kpis.nbconvert.ipynb"
        if analysis_file.exists():
            print(f"Analysis generated: {analysis_file}")
        else:
            print(f"Warning: Expected analysis file not found: {analysis_file}")
        
    except KeyboardInterrupt:
        print(f"\nPipeline interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\nPipeline failed with error: {e}")
        logger.error(f"Pipeline failed: {e}")
        sys.exit(1)
    finally:
        # Restore original working directory
        os.chdir(original_cwd)
        print(f"Restored directory: {original_cwd}")
    
    print(f"\nSimulation pipeline complete!")
    print(f"{'='*50}")
    print(f"Results available in: {results_dir}")
    print(f"Logs available in: {logs_dir}")
    print(f"Analysis available in: {results_dir}/plot_kpis.nbconvert.ipynb")
    
    logger.info("Simulation pipeline complete!")
    logger.info("Check results/ directory for outputs")

if __name__ == "__main__":
    main()