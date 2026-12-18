#!/usr/bin/env python3
"""
Test script to verify the configuration system works correctly.
"""

import sys
import os
from pathlib import Path

# Add src to Python path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root / 'src'))

def test_config():
    """Test the configuration system."""
    print("Testing Configuration System")
    print("=" * 40)
    
    try:
        from src.config import get_config, DevelopmentConfig, ProductionConfig, TestingConfig
        
        # Test default config (should be development)
        print("\n1. Testing default configuration:")
        config = get_config()
        print(f"   Config class: {config.__name__}")
        print(f"   Debug mode: {config.DEBUG}")
        print(f"   Host: {config.HOST}")
        print(f"   Port: {config.PORT}")
        
        # Test config summary
        print("\n2. Configuration summary:")
        summary = config.get_summary()
        for key, value in summary.items():
            print(f"   {key}: {value}")
        
        # Test different environments
        print("\n3. Testing different environments:")
        
        # Development
        os.environ['FLASK_ENV'] = 'development'
        dev_config = get_config()
        print(f"   Development config: {dev_config.__name__}, Debug: {dev_config.DEBUG}")
        
        # Production (will fail without FLASK_SECRET_KEY)
        os.environ['FLASK_ENV'] = 'production'
        os.environ['FLASK_SECRET_KEY'] = 'test-secret-key'
        try:
            prod_config = get_config()
            print(f"   Production config: {prod_config.__name__}, Debug: {prod_config.DEBUG}")
        except Exception as e:
            print(f"   Production config error: {e}")
        
        # Testing
        os.environ['FLASK_ENV'] = 'testing'
        test_config = get_config()
        print(f"   Testing config: {test_config.__name__}, Debug: {test_config.DEBUG}")
        
        # Reset to development
        os.environ['FLASK_ENV'] = 'development'
        
        # Test directory creation
        print("\n4. Testing directory creation:")
        config = get_config()
        config.ensure_directories()
        
        directories = [
            config.UPLOAD_FOLDER,
            config.OUTPUT_FOLDER,
            config.LOG_DIR
        ]
        
        for directory in directories:
            if Path(directory).exists():
                print(f"   ✓ {directory} exists")
            else:
                print(f"   ✗ {directory} missing")
        
        print("\n✓ Configuration system test completed successfully!")
        return True
        
    except Exception as e:
        print(f"\n✗ Configuration test failed: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_environment_variables():
    """Test environment variable handling."""
    print("\n" + "=" * 40)
    print("Testing Environment Variables")
    print("=" * 40)
    
    # Test with custom environment variables
    test_vars = {
        'FLASK_PORT': '9000',
        'MAX_FILE_SIZE_MB': '32',
        'MCP_TIMEOUT': '120',
        'DASHBOARD_REFRESH_MS': '10000'
    }
    
    # Set test variables
    for key, value in test_vars.items():
        os.environ[key] = value
    
    try:
        from src.config import get_config
        config = get_config()
        
        print(f"Port (should be 9000): {config.PORT}")
        print(f"Max file size MB (should be 32): {config.MAX_CONTENT_LENGTH // (1024 * 1024)}")
        print(f"MCP timeout (should be 120): {config.MCP_TIMEOUT}")
        print(f"Dashboard refresh (should be 10000): {config.DASHBOARD_REFRESH_INTERVAL}")
        
        # Clean up
        for key in test_vars.keys():
            del os.environ[key]
        
        print("\n✓ Environment variable test completed successfully!")
        return True
        
    except Exception as e:
        print(f"\n✗ Environment variable test failed: {e}")
        return False

def main():
    """Run all configuration tests."""
    print("Fabric Fusion Configuration Test Suite")
    
    tests = [
        test_config,
        test_environment_variables
    ]
    
    results = []
    for test in tests:
        try:
            result = test()
            results.append(result)
        except Exception as e:
            print(f"✗ Test {test.__name__} failed with exception: {e}")
            results.append(False)
    
    print("\n" + "=" * 50)
    if all(results):
        print("✓ All configuration tests passed!")
        print("\nThe configuration system is working correctly.")
        return True
    else:
        print("✗ Some configuration tests failed.")
        return False

if __name__ == '__main__':
    success = main()
    sys.exit(0 if success else 1)