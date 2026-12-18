#!/usr/bin/env python3
"""
Test script for CLI service merge functionality.
"""

import asyncio
import sys
import os
from pathlib import Path

# Add the src directory to the Python path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from src.web.cli_service import CLIService


async def test_cli_merge():
    """Test the CLI service merge functionality with the provided URLs."""
    
    # Initialize the CLI service
    cli_service = CLIService()
    
    # Test URLs provided by the user
    model_url = "https://c09db28732f1.ngrok-free.app/uploads/20250802_200824_model.jpg"
    swatch_url = "https://c09db28732f1.ngrok-free.app/uploads/20250802_200828_pattern.jpg"
    
    # Test parameters
    instructions = "Replace the skirt with the pattern"
    quantity = 1
    output_path = "test_output/merged_skirt.jpg"
    batch_id = "test_skirt_merge_001"
    
    print("Testing CLI service merge functionality...")
    print(f"Model URL: {model_url}")
    print(f"Swatch URL: {swatch_url}")
    print(f"Instructions: {instructions}")
    print(f"Quantity: {quantity}")
    print(f"Output path: {output_path}")
    print(f"Batch ID: {batch_id}")
    print("-" * 50)
    
    try:
        # Call the CLI service
        result = await cli_service.merge_swatch_batch(
            model_image=model_url,
            swatch_image=swatch_url,
            instructions=instructions,
            quantity=quantity,
            output_path=output_path,
            batch_id=batch_id
        )
        
        print("CLI Service Result:")
        print(f"Result: {result}")
        
        if "error" in result:
            print(f"❌ Error: {result['error']}")
            if "details" in result:
                print(f"Details: {result['details']}")
            return False
        else:
            print("✅ CLI service call completed successfully!")
            return True
            
    except Exception as e:
        print(f"❌ Exception occurred: {str(e)}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    success = asyncio.run(test_cli_merge())
    sys.exit(0 if success else 1) 