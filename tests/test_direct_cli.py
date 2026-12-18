#!/usr/bin/env python3
"""
Test direct CLI invocation of generate_image.py with the provided URLs.
"""

import subprocess
import sys
import os
from pathlib import Path


def test_direct_cli():
    """Test direct CLI invocation with the provided URLs."""
    
    # Test URLs provided by the user
    model_url = "https://c09db28732f1.ngrok-free.app/uploads/20250802_200824_model.jpg"
    swatch_url = "https://c09db28732f1.ngrok-free.app/uploads/20250802_200828_pattern.jpg"
    
    # Test parameters
    instructions = "Replace the skirt with the pattern"
    quantity = 1
    output_path = "test_output/merged_skirt_direct.jpg"
    batch_id = "test_skirt_merge_direct_001"
    
    print("Testing direct CLI invocation...")
    print(f"Model URL: {model_url}")
    print(f"Swatch URL: {swatch_url}")
    print(f"Instructions: {instructions}")
    print(f"Quantity: {quantity}")
    print(f"Output path: {output_path}")
    print(f"Batch ID: {batch_id}")
    print("-" * 50)
    
    # Create output directory
    output_dir = Path(output_path).parent
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # Build the command
    command = [
        sys.executable, "generate_image.py",
        "--json",  # Request JSON output
        "--log-dir", "volatile/logs",
        "merge",
        model_url,
        swatch_url,
        output_path,
        "--instructions", instructions,
        "--quantity", str(quantity),
        "--batch-id", batch_id
    ]
    
    print(f"Executing command: {' '.join(command)}")
    print("-" * 50)
    
    try:
        # Execute the command
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=300  # 5 minute timeout
        )
        
        print(f"Return code: {result.returncode}")
        print(f"STDOUT:\n{result.stdout}")
        if result.stderr:
            print(f"STDERR:\n{result.stderr}")
        
        if result.returncode == 0:
            print("✅ Direct CLI invocation completed successfully!")
            return True
        else:
            print(f"❌ Direct CLI invocation failed with return code {result.returncode}")
            return False
            
    except subprocess.TimeoutExpired:
        print("❌ Command timed out after 5 minutes")
        return False
    except Exception as e:
        print(f"❌ Exception occurred: {str(e)}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    success = test_direct_cli()
    sys.exit(0 if success else 1) 