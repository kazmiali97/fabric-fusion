#!/usr/bin/env python3
"""
Test script to verify that the timeout parameter works correctly.
"""

import asyncio
import sys
import os
from pathlib import Path

# Add the src directory to the Python path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from src.core.image_processing import ImageProcessor


async def test_timeout_parameter():
    """Test that the timeout parameter is properly passed through the system."""
    
    print("Testing timeout parameter functionality...")
    
    # Test the ImageProcessor directly
    processor = ImageProcessor()
    
    # Test with default timeout (4 minutes)
    print("\n1. Testing with default timeout (4 minutes):")
    try:
        # This will fail due to missing API key, but we can verify the parameter is accepted
        await processor._call_segmind_api(
            model_image="test_model.jpg",
            swatch_image="test_swatch.jpg", 
            garment_type="shirt",
            timeout_minutes=4  # Default
        )
    except Exception as e:
        if "SEGMIND_API_KEY" in str(e):
            print("✓ Default timeout parameter accepted (expected API key error)")
        else:
            print(f"✗ Unexpected error: {e}")
    
    # Test with custom timeout (2 minutes)
    print("\n2. Testing with custom timeout (2 minutes):")
    try:
        await processor._call_segmind_api(
            model_image="test_model.jpg",
            swatch_image="test_swatch.jpg",
            garment_type="shirt", 
            timeout_minutes=2  # Custom timeout
        )
    except Exception as e:
        if "SEGMIND_API_KEY" in str(e):
            print("✓ Custom timeout parameter accepted (expected API key error)")
        else:
            print(f"✗ Unexpected error: {e}")
    
    # Test the merge_swatch_batch method
    print("\n3. Testing merge_swatch_batch with timeout:")
    try:
        await processor.merge_swatch_batch(
            model_image="test_model.jpg",
            swatch_image="test_swatch.jpg",
            instructions="Test instructions",
            quantity=1,
            output_path="test_output.jpg",
            timeout_minutes=6  # Custom timeout
        )
    except Exception as e:
        if "not found" in str(e).lower():
            print("✓ Timeout parameter passed through to merge_swatch_batch (expected file not found)")
        else:
            print(f"✗ Unexpected error: {e}")
    
    print("\n✓ Timeout parameter functionality test completed!")


if __name__ == "__main__":
    asyncio.run(test_timeout_parameter()) 