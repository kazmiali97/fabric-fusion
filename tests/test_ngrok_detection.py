#!/usr/bin/env python3
"""
Test script to demonstrate ngrok detection functionality.
"""

import requests
import json
import time

def test_ngrok_detection():
    """Test the ngrok detection functionality."""
    print("🧪 Testing ngrok detection functionality")
    print("=" * 50)
    
    # Test 1: No ngrok running
    print("\n1️⃣  Testing with no ngrok running...")
    try:
        response = requests.get('http://localhost:35469/api/ngrok-status', timeout=5)
        if response.status_code == 200:
            data = response.json()
            print(f"   ✅ ngrok_running: {data['ngrok_running']}")
            print(f"   ✅ port_match: {data['port_match']}")
            print(f"   ✅ public_url: {data['public_url']}")
            print(f"   ✅ app_port: {data['app_port']}")
        else:
            print(f"   ❌ HTTP {response.status_code}")
    except Exception as e:
        print(f"   ❌ Error: {e}")
    
    # Test 2: ngrok running on wrong port
    print("\n2️⃣  Testing with ngrok on wrong port...")
    print("   Please run: ngrok http 8080")
    input("   Press Enter when ngrok is running on port 8080...")
    
    try:
        response = requests.get('http://localhost:35469/api/ngrok-status', timeout=5)
        if response.status_code == 200:
            data = response.json()
            print(f"   ✅ ngrok_running: {data['ngrok_running']}")
            print(f"   ✅ port_match: {data['port_match']}")
            print(f"   ✅ public_url: {data['public_url']}")
            print(f"   ✅ app_port: {data['app_port']}")
        else:
            print(f"   ❌ HTTP {response.status_code}")
    except Exception as e:
        print(f"   ❌ Error: {e}")
    
    # Test 3: ngrok running on correct port
    print("\n3️⃣  Testing with ngrok on correct port...")
    print("   Please run: ngrok http 35469")
    input("   Press Enter when ngrok is running on port 35469...")
    
    try:
        response = requests.get('http://localhost:35469/api/ngrok-status', timeout=5)
        if response.status_code == 200:
            data = response.json()
            print(f"   ✅ ngrok_running: {data['ngrok_running']}")
            print(f"   ✅ port_match: {data['port_match']}")
            print(f"   ✅ public_url: {data['public_url']}")
            print(f"   ✅ app_port: {data['app_port']}")
        else:
            print(f"   ❌ HTTP {response.status_code}")
    except Exception as e:
        print(f"   ❌ Error: {e}")
    
    print("\n🎉 Testing complete!")

if __name__ == '__main__':
    test_ngrok_detection() 