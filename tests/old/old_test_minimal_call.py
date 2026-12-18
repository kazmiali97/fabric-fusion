#!/usr/bin/env python3
"""
Test calling tools on the minimal MCP server.
"""

import json
import subprocess
import sys
import time

def test_minimal_call():
    """Test calling a tool on minimal MCP server."""
    print("Testing minimal MCP server tool call...")
    
    # Start the minimal MCP server
    server_process = subprocess.Popen(
        [sys.executable, "test_minimal_mcp.py"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True
    )
    
    try:
        # Send initialization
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
        
        init_json = json.dumps(init_request) + "\n"
        server_process.stdin.write(init_json)
        server_process.stdin.flush()
        
        # Read init response
        init_response = server_process.stdout.readline()
        print(f"Init response: {init_response.strip()}")
        
        time.sleep(0.2)
        
        # Send tool call
        tool_request = {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {
                "name": "test_tool",
                "arguments": {
                    "message": "Hello from test!"
                }
            }
        }
        
        tool_json = json.dumps(tool_request) + "\n"
        server_process.stdin.write(tool_json)
        server_process.stdin.flush()
        
        # Read tool response
        tool_response = server_process.stdout.readline()
        print(f"Tool response: {tool_response.strip()}")
        
    except Exception as e:
        print(f"Error: {e}")
    finally:
        if server_process.poll() is None:
            server_process.terminate()

if __name__ == "__main__":
    test_minimal_call()