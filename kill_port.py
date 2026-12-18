#!/usr/bin/env python3
"""
Utility script to kill processes running on a specific port.
Usage: python kill_port.py <port_number>
"""

import sys
import subprocess
import time

def kill_port(port):
    """Kill all processes using the specified port."""
    try:
        # Find processes using the port
        result = subprocess.run(['lsof', '-ti', f':{port}'], 
                              capture_output=True, text=True)
        
        if not result.stdout.strip():
            print(f"✅ No processes found using port {port}")
            return True
        
        pids = result.stdout.strip().split('\n')
        print(f"🔍 Found {len(pids)} process(es) using port {port}")
        
        for pid in pids:
            if pid.strip():
                print(f"🧹 Killing process {pid.strip()}")
                try:
                    # Try SIGTERM first (graceful shutdown)
                    subprocess.run(['kill', '-TERM', pid.strip()], 
                                 capture_output=True)
                    time.sleep(0.5)  # Give it a moment to terminate
                    
                    # Check if process is still running
                    check_result = subprocess.run(['ps', '-p', pid.strip()], 
                                                capture_output=True, text=True)
                    if check_result.stdout.strip():
                        print(f"⚠️  Process {pid.strip()} still running, using SIGKILL")
                        subprocess.run(['kill', '-9', pid.strip()], 
                                     capture_output=True)
                except Exception as e:
                    print(f"❌ Failed to kill process {pid.strip()}: {e}")
        
        # Wait a moment and check if processes are gone
        time.sleep(1)
        result = subprocess.run(['lsof', '-ti', f':{port}'], 
                              capture_output=True, text=True)
        
        if not result.stdout.strip():
            print(f"✅ Successfully freed port {port}")
            return True
        else:
            print(f"⚠️  Some processes may still be using port {port}")
            return False
            
    except Exception as e:
        print(f"❌ Error: {e}")
        return False

if __name__ == '__main__':
    if len(sys.argv) != 2:
        print("Usage: python kill_port.py <port_number>")
        print("Example: python kill_port.py 35469")
        sys.exit(1)
    
    try:
        port = int(sys.argv[1])
    except ValueError:
        print("❌ Port must be a number")
        sys.exit(1)
    
    success = kill_port(port)
    sys.exit(0 if success else 1) 