#!/usr/bin/env python3
"""
Test script to verify MCP server integration works correctly.
This simulates how the web app communicates with the MCP server.
"""

import sys
import os
import asyncio

# Add src to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from src.web.mcp_service import MCPService

async def test_mcp_integration():
    """Test MCP server integration."""
    print("Testing MCP server integration...")
    
    # Initialize MCP service
    mcp_service = MCPService()
    
    # Test 1: Predict processing time
    print("\nTest 1: Testing predict_processing_time...")
    try:
        result = await mcp_service.predict_processing_time(3)
        print(f"✅ Prediction result: {result}")
    except Exception as e:
        print(f"❌ Prediction failed: {e}")
    
    # Test 2: List logs
    print("\nTest 2: Testing list_logs...")
    try:
        result = await mcp_service.list_logs("2024-01-01", "2024-12-31")
        print(f"✅ Logs result: {result}")
    except Exception as e:
        print(f"❌ List logs failed: {e}")
    
    # Test 3: Merge swatch (testing mode)
    print("\nTest 3: Testing merge_swatch with fake image...")
    try:
        # Use a fake image path to trigger testing mode
        result = await mcp_service.merge_swatch_batch(
            model_image="fake_test_model.jpg",
            swatch_image="test_swatch.jpg", 
            instructions="test merge",
            quantity=2,
            output_path="test_output.jpg"
        )
        print(f"✅ Merge result: {result}")
    except Exception as e:
        print(f"❌ Merge failed: {e}")

if __name__ == "__main__":
    asyncio.run(test_mcp_integration())