#!/usr/bin/env python3
"""
Test script to verify the web application components work correctly.
"""

import sys
import os
from pathlib import Path

# Add src to Python path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root / 'src'))

# Set required environment variables
os.environ.setdefault('LOG_DIR', str(project_root / 'volatile' / 'logs'))

def test_imports():
    """Test that all modules can be imported."""
    print("Testing imports...")
    
    try:
        from src.web.app import app
        print("✓ Flask app imports successfully")
    except Exception as e:
        print(f"✗ Flask app import failed: {e}")
        return False
    
    try:
        from src.web.cli_service import CLIService
        print("✓ CLI service imports successfully")
    except Exception as e:
        print(f"✗ CLI service import failed: {e}")
        return False
    
    try:
        from src.web.batch_manager import BatchManager
        print("✓ Batch manager imports successfully")
    except Exception as e:
        print(f"✗ Batch manager import failed: {e}")
        return False
    
    try:
        from src.core.database import SwatchLogger
        print("✓ Database logger imports successfully")
    except Exception as e:
        print(f"✗ Database logger import failed: {e}")
        return False
    
    return True

def test_directories():
    """Test that required directories exist."""
    print("\nTesting directories...")
    
    required_dirs = [
        'volatile/uploads',
        'volatile/output', 
        'volatile/logs',
        'src/web/templates'
    ]
    
    all_exist = True
    for dir_path in required_dirs:
        full_path = project_root / dir_path
        if full_path.exists():
            print(f"✓ {dir_path} exists")
        else:
            print(f"✗ {dir_path} missing")
            all_exist = False
    
    return all_exist

def test_templates():
    """Test that template files exist."""
    print("\nTesting templates...")
    
    required_templates = [
        'base.html',
        'login.html', 
        'dashboard.html',
        'new_batch.html',
        'review_results.html',
        'history.html',
        '404.html'
    ]
    
    template_dir = project_root / 'src/web/templates'
    all_exist = True
    
    for template in required_templates:
        template_path = template_dir / template
        if template_path.exists():
            print(f"✓ {template} exists")
        else:
            print(f"✗ {template} missing")
            all_exist = False
    
    return all_exist

def test_cli_script_exists():
    """Test that CLI script exists."""
    print("\nTesting CLI script...")
    
    cli_script = project_root / 'generate_image.py'
    if cli_script.exists():
        print("✓ CLI script exists")
        return True
    else:
        print("✗ CLI script missing")
        return False

def main():
    """Run all tests."""
    print("Fabric Fusion Web Application Test Suite")
    print("=" * 50)
    
    tests = [
        test_directories,
        test_templates, 
        test_imports,
        test_cli_script_exists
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
        print("✓ All tests passed! Web application should work correctly.")
        print("\nTo start the web application:")
        print("  python run_web_app.py")
        print("\nThen visit: http://localhost:5000")
        return True
    else:
        print("✗ Some tests failed. Please fix the issues above.")
        return False

if __name__ == '__main__':
    success = main()
    sys.exit(0 if success else 1)