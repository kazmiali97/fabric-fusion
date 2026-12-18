#!/usr/bin/env python3
"""
Final integration test with real files.
"""

import sys
import os
import asyncio

# Add src to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from src.web.cli_service import CLIService

async def test_final_integration():
    """Test with real test files."""
    print("Testing final integration with real test files...")
    
    # Initialize CLI service
    cli_service = CLIService()
    
    # Test merge_swatch with actual test files
    print("\nTesting merge_swatch with real test files...")
    try:
        result = await cli_service.merge_swatch_batch(
            model_image="tests/test_images/fake_model.jpg",  # Uses testing mode
            swatch_image="tests/test_images/swatch.jpg",
            instructions="test merge with real files",
            quantity=2,
            output_path="volatile/output/final_test.jpg"
        )
        print(f"✅ Merge result: {result}")
    except Exception as e:
        print(f"❌ Merge failed: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(test_final_integration())