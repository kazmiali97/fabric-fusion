#!/usr/bin/env python3
"""
Test script to list available MCP tools.
"""

import json
import subprocess
import sys
import time

def test_mcp_tools():
    """Test MCP tools listing."""
    print("Testing MCP tools listing...")
    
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
        if init_response:
            init_result = json.loads(init_response.strip())
            print(f"Initialization: {init_result}")
        
        # Wait a moment
        time.sleep(0.2)
        
        # List tools
        tools_request = {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/list",
            "params": {}
        }
        
        # Send tools request
        tools_json = json.dumps(tools_request) + "\n"
        server_process.stdin.write(tools_json)
        server_process.stdin.flush()
        
        # Read tools response
        tools_response = server_process.stdout.readline()
        if tools_response:
            tools_result = json.loads(tools_response.strip())
            print(f"Tools: {tools_result}")
            
            # If we have tools, try calling one
            if "result" in tools_result and "tools" in tools_result["result"]:
                tools_list = tools_result["result"]["tools"]
                print(f"Available tools: {[tool['name'] for tool in tools_list]}")
                
                # Try calling predict_processing_seconds
                if any(tool['name'] == 'predict_processing_seconds' for tool in tools_list):
                    call_request = {
                        "jsonrpc": "2.0",
                        "id": 3,
                        "method": "tools/call",
                        "params": {
                            "name": "predict_processing_seconds",
                            "arguments": {
                                "output_image_quantity": 3
                            }
                        }
                    }
                    
                    call_json = json.dumps(call_request) + "\n"
                    server_process.stdin.write(call_json)
                    server_process.stdin.flush()
                    
                    call_response = server_process.stdout.readline()
                    if call_response:
                        call_result = json.loads(call_response.strip())
                        print(f"Tool call result: {call_result}")
        
    except Exception as e:
        print(f"Error: {e}")
    finally:
        if server_process.poll() is None:
            server_process.terminate()

if __name__ == "__main__":
    test_mcp_tools()