#!/usr/bin/env python3
"""
Test script with longer timeout for Segmind API.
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


async def test_longer_timeout():
    """Test the Segmind API with a longer timeout."""
    
    api_url = "https://api.segmind.com/workflows/688ec2dfb21edd4d1857d85a-v1"
    api_key = os.getenv('SEGMIND_API_KEY')
    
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
    
    print("Testing Segmind API with longer timeout...")
    print(f"Model URL: {model_url}")
    print(f"Swatch URL: {swatch_url}")
    print("-" * 50)
    
    try:
        # Make initial API request
        print("Making initial API request...")
        response = requests.post(api_url, json=data, headers=headers)
        response.raise_for_status()
        result = response.json()
        
        print(f"Initial response: {json.dumps(result, indent=2)}")
        
        if "poll_url" in result:
            poll_url = result["poll_url"]
            request_id = result.get("request_id", "unknown")
            
            print(f"Job queued with ID: {request_id}")
            print(f"Poll URL: {poll_url}")
            print("Polling for completion (up to 10 minutes)...")
            print("-" * 50)
            
            # Poll for completion with longer timeout (10 minutes)
            for attempt in range(150):  # 150 attempts × 4 seconds = 10 minutes
                await asyncio.sleep(4)  # Wait 4 seconds between polls
                
                print(f"Poll attempt {attempt + 1}/150...")
                
                poll_response = requests.get(poll_url, headers=headers)
                poll_response.raise_for_status()
                poll_data = poll_response.json()
                
                status = poll_data.get("status", "")
                print(f"Status: {status}")
                
                if status == "SUCCEEDED":
                    output_url = poll_data.get("output_image")
                    if output_url:
                        print(f"✅ Job completed successfully!")
                        print(f"Output URL: {output_url}")
                        
                        # Download the result
                        output_path = "test_output/merged_skirt_result.jpg"
                        os.makedirs(os.path.dirname(output_path), exist_ok=True)
                        
                        print(f"Downloading result to: {output_path}")
                        img_response = requests.get(output_url)
                        img_response.raise_for_status()
                        
                        with open(output_path, 'wb') as f:
                            f.write(img_response.content)
                        
                        print(f"✅ Image saved to: {output_path}")
                        return True
                    else:
                        print("❌ Job succeeded but no output URL returned")
                        return False
                        
                elif status in ["FAILED", "CANCELLED"]:
                    error_msg = poll_data.get("error", "Unknown error")
                    print(f"❌ Job {status.lower()}: {error_msg}")
                    return False
                    
                # Status is likely "PROCESSING" or "QUEUED", continue polling
                print(f"Job still processing... (attempt {attempt + 1}/150)")
                
            print("❌ Job did not complete within 10 minutes")
            return False
            
        else:
            print(f"❌ Unexpected response format: {result}")
            return False
            
    except Exception as e:
        print(f"❌ Exception: {str(e)}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    print("Testing Segmind API with longer timeout...")
    print("=" * 50)
    
    success = asyncio.run(test_longer_timeout())
    
    print("\n" + "=" * 50)
    if success:
        print("✅ Test completed successfully!")
        print("The CLI service should work with a longer timeout.")
    else:
        print("❌ Test failed!")
    
    sys.exit(0 if success else 1) 