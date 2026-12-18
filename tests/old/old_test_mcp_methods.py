#!/usr/bin/env python3
"""
Test different MCP methods to find the correct one.
"""

import json
import subprocess
import sys
import time

def test_mcp_method(method_name, params=None):
    """Test a specific MCP method."""
    if params is None:
        params = {}
        
    print(f"\nTesting method: {method_name}")
    
    # Start the MCP server as a subprocess
    server_process = subprocess.Popen(
        [sys.executable, "run_mcp_server.py"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True
    )
    
    try:
        # Wait a moment for the server to start
        time.sleep(0.1)
        
        # Send MCP initialization handshake
        init_request = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {
                    "tools": {}
                },
                "clientInfo": {
                    "name": "test-client",
                    "version": "1.0.0"
                }
            }
        }
        
        # Send initialization request
        init_json = json.dumps(init_request) + "\n"
        server_process.stdin.write(init_json)
        server_process.stdin.flush()
        
        # Read initialization response
        init_response = server_process.stdout.readline()
        time.sleep(0.2)
        
        # Test the method
        request = {
            "jsonrpc": "2.0",
            "id": 2,
            "method": method_name,
            "params": params
        }
        
        # Send request
        request_json = json.dumps(request) + "\n"
        server_process.stdin.write(request_json)
        server_process.stdin.flush()
        
        # Read response
        response = server_process.stdout.readline()
        if response:
            result = json.loads(response.strip())
            print(f"Response: {result}")
        else:
            print("No response received")
        
    except Exception as e:
        print(f"Error: {e}")
    finally:
        if server_process.poll() is None:
            server_process.terminate()

def main():
    """Test various MCP methods."""
    # Try different method names
    methods_to_test = [
        "tools/list",
        "list_tools", 
        "listTools",
        "tools/call",
        "call_tool"
    ]
    
    for method in methods_to_test:
        test_mcp_method(method)
    
    # Try a specific tool call
    test_mcp_method("tools/call", {
        "name": "predict_processing_seconds",
        "arguments": {"output_image_quantity": 3}
    })

if __name__ == "__main__":
    main()