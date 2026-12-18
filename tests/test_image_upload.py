#!/usr/bin/env python3
"""
Quick test to verify image upload functionality.
"""

import requests
import json
from pathlib import Path

def test_upload_api():
    """Test the upload API endpoint."""
    base_url = "http://127.0.0.1:8080"
    
    print("🧪 Testing Image Upload API")
    print("=" * 40)
    
    # First, need to login to get session
    print("1. Testing login...")
    login_data = {'email': 'lead@example.com'}
    
    session = requests.Session()
    response = session.post(f"{base_url}/login", data=login_data)
    
    if response.status_code == 200 or response.status_code == 302:
        print("✅ Login successful")
    else:
        print(f"❌ Login failed: {response.status_code}")
        return
    
    # Test file upload
    print("2. Testing file upload...")
    
    # Check if test files exist
    upload_dir = Path("volatile/uploads")
    test_files = list(upload_dir.glob("*.jpg"))
    
    if not test_files:
        print("❌ No test images found in volatile/uploads/")
        return
    
    test_file = test_files[0]
    print(f"   Using test file: {test_file.name}")
    
    # Upload the file
    with open(test_file, 'rb') as f:
        files = {'file': (test_file.name, f, 'image/jpeg')}
        data = {'type': 'model'}
        
        response = session.post(f"{base_url}/api/upload", files=files, data=data)
    
    if response.status_code == 200:
        result = response.json()
        print("✅ Upload successful!")
        print(f"   Filename: {result.get('filename')}")
        print(f"   URL: {result.get('url')}")
        
        # Test if uploaded file is accessible
        file_url = f"{base_url}{result.get('url')}"
        file_response = session.get(file_url)
        
        if file_response.status_code == 200:
            print("✅ Uploaded file is accessible via URL")
        else:
            print(f"❌ Uploaded file not accessible: {file_response.status_code}")
            
    else:
        print(f"❌ Upload failed: {response.status_code}")
        try:
            error = response.json()
            print(f"   Error: {error}")
        except:
            print(f"   Response: {response.text}")

if __name__ == "__main__":
    try:
        test_upload_api()
    except Exception as e:
        print(f"❌ Test failed with error: {e}")
        import traceback
        traceback.print_exc()