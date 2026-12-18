#!/usr/bin/env python3
"""
Test script to debug Segmind API calls.
"""

import asyncio
import os
import sys
import requests
import json
from pathlib import Path

# Add the src directory to the Python path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from dotenv import load_dotenv
load_dotenv()

from src.core.image_processing import ImageProcessor


async def test_segmind_api():
    """Test the Segmind API call directly."""
    
    # Test URLs provided by the user
    model_url = "https://c09db28732f1.ngrok-free.app/uploads/20250802_200824_model.jpg"
    swatch_url = "https://c09db28732f1.ngrok-free.app/uploads/20250802_200828_pattern.jpg"
    
    print("Testing Segmind API directly...")
    print(f"Model URL: {model_url}")
    print(f"Swatch URL: {swatch_url}")
    print(f"API Key: {os.getenv('SEGMIND_API_KEY')[:10]}...")
    print("-" * 50)
    
    # Initialize processor
    processor = ImageProcessor()
    
    try:
        # Test the API call directly
        result = await processor._call_segmind_api(
            model_image=model_url,
            swatch_image=swatch_url,
            garment_type="skirt"
        )
        
        print(f"✅ API call successful!")
        print(f"Result: {result}")
        return True
        
    except Exception as e:
        print(f"❌ API call failed: {str(e)}")
        import traceback
        traceback.print_exc()
        return False


def test_api_request_format():
    """Test the API request format manually."""
    
    api_url = "https://api.segmind.com/workflows/688ec2dfb21edd4d1857d85a-v1"
    api_key = os.getenv('SEGMIND_API_KEY')
    
    if not api_key:
        print("❌ SEGMIND_API_KEY not found in environment")
        return False
    
    # Test URLs
    model_url = "https://c09db28732f1.ngrok-free.app/uploads/20250802_200824_model.jpg"
    swatch_url = "https://c09db28732f1.ngrok-free.app/uploads/20250802_200828_pattern.jpg"
    
    headers = {
        "x-api-key": api_key,
        "Content-Type": "application/json"
    }
    
    data = {
        "model_image": model_url,
        "fabric_image": swatch_url,
        "select_dress": "skirt"
    }
    
    print("Testing API request format...")
    print(f"URL: {api_url}")
    print(f"Headers: {headers}")
    print(f"Data: {json.dumps(data, indent=2)}")
    print("-" * 50)
    
    try:
        response = requests.post(api_url, json=data, headers=headers)
        
        print(f"Status Code: {response.status_code}")
        print(f"Response Headers: {dict(response.headers)}")
        print(f"Response Body: {response.text}")
        
        if response.status_code == 200:
            print("✅ API request successful!")
            return True
        else:
            print(f"❌ API request failed with status {response.status_code}")
            return False
            
    except Exception as e:
        print(f"❌ Exception during API request: {str(e)}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    print("Testing Segmind API...")
    print("=" * 50)
    
    # Test 1: Manual API request
    print("Test 1: Manual API request")
    success1 = test_api_request_format()
    print()
    
    # Test 2: Using ImageProcessor
    print("Test 2: Using ImageProcessor")
    success2 = asyncio.run(test_segmind_api())
    
    print("\n" + "=" * 50)
    if success1 and success2:
        print("✅ All tests passed!")
    else:
        print("❌ Some tests failed!")
    
    sys.exit(0 if (success1 and success2) else 1) 