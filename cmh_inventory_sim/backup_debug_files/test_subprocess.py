import subprocess
import sys
import os
from pathlib import Path

def test_subprocess():
    """Test if the subprocess call works."""
    print("Testing subprocess call...")
    
    # Get current directory
    script_dir = Path(__file__).parent.absolute()
    print(f"Current directory: {script_dir}")
    
    # Check if the script exists
    script_path = script_dir / "scripts" / "run_scenarios.py"
    print(f"Script path: {script_path}")
    print(f"Script exists: {script_path.exists()}")
    
    # Try running with real-time output
    print("\nTrying subprocess with real-time output...")
    try:
        # Change to the script directory
        os.chdir(script_dir)
        print(f"Changed to: {os.getcwd()}")
        
        # Run with real-time output
        process = subprocess.Popen(
            ["python", "scripts/run_scenarios.py"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
            universal_newlines=True
        )
        
        print("Process started, reading output...")
        
        # Read output in real-time
        while True:
            output = process.stdout.readline()
            if output == '' and process.poll() is not None:
                break
            if output:
                print(f"OUTPUT: {output.strip()}")
        
        # Get return code
        return_code = process.poll()
        print(f"Process finished with return code: {return_code}")
        
        # Get any remaining output
        stdout, stderr = process.communicate()
        if stdout:
            print(f"Remaining stdout: {stdout}")
        if stderr:
            print(f"Stderr: {stderr}")
            
    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    test_subprocess() 