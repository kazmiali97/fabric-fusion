#!/usr/bin/env python3
"""
Test script to verify the MCP server asyncio fix.
"""

import asyncio
import sys
import os

# Add the src directory to the Python path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from src.web.mcp_service import MCPService


async def test_mcp_service():
    """Test the MCP service to ensure asyncio conflicts are resolved."""
    try:
        service = MCPService()
        print("Testing MCP service...")
        
        # Test a simple tool call
        result = await service.invoke_tool('list_logs', {'begin_date': '2024-01-01', 'end_date': '2024-12-31'})
        print(f"Test result: {result}")
        
        return True
    except Exception as e:
        print(f"Test failed with error: {e}")
        return False


if __name__ == "__main__":
    success = asyncio.run(test_mcp_service())
    if success:
        print("✅ MCP service test passed - asyncio conflict resolved!")
    else:
        print("❌ MCP service test failed")
        sys.exit(1) 