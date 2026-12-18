#!/usr/bin/env python3
"""
Test complete MCP protocol sequence.
"""

import json
import subprocess
import sys
import time

def test_full_protocol():
    """Test complete MCP protocol with all steps."""
    print("Testing complete MCP protocol...")
    
    server_process = subprocess.Popen(
        [sys.executable, "test_minimal_mcp.py"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True
    )
    
    try:
        time.sleep(0.1)
        
        # Step 1: Initialize
        init_request = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "clientInfo": {"name": "test-client", "version": "1.0.0"}
            }
        }
        
        print("1. Sending initialize...")
        server_process.stdin.write(json.dumps(init_request) + "\n")
        server_process.stdin.flush()
        
        init_response = server_process.stdout.readline()
        print(f"   Response: {init_response.strip()}")
        
        time.sleep(0.1)
        
        # Step 2: Send initialized notification (this might be required)
        initialized_notification = {
            "jsonrpc": "2.0",
            "method": "initialized",
            "params": {}
        }
        
        print("2. Sending initialized notification...")
        server_process.stdin.write(json.dumps(initialized_notification) + "\n")
        server_process.stdin.flush()
        
        time.sleep(0.1)
        
        # Step 3: List tools first
        list_tools_request = {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/list",
            "params": {}
        }
        
        print("3. Listing tools...")
        server_process.stdin.write(json.dumps(list_tools_request) + "\n")
        server_process.stdin.flush()
        
        list_response = server_process.stdout.readline()
        print(f"   Response: {list_response.strip()}")
        
        time.sleep(0.1)
        
        # Step 4: Call tool
        tool_request = {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "test_tool",
                "arguments": {
                    "message": "Hello from test!"
                }
            }
        }
        
        print("4. Calling tool...")
        server_process.stdin.write(json.dumps(tool_request) + "\n")
        server_process.stdin.flush()
        
        tool_response = server_process.stdout.readline()
        print(f"   Response: {tool_response.strip()}")
        
    except Exception as e:
        print(f"Error: {e}")
    finally:
        if server_process.poll() is None:
            server_process.terminate()

if __name__ == "__main__":
    test_full_protocol()