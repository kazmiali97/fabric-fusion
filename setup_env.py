#!/usr/bin/env python3
"""
Helper script to set up environment variables for the Fabric Fusion project.
This script creates a .env file from the template if it doesn't exist.
"""

import os
import shutil
from pathlib import Path


def setup_environment():
    """Set up the .env file from template if it doesn't exist."""
    project_root = Path(__file__).parent
    env_file = project_root / '.env'
    template_file = project_root / '.env.template'
    
    if env_file.exists():
        return
    
    if not template_file.exists():
        return
    
    # Copy template to .env
    shutil.copy2(template_file, env_file)


if __name__ == '__main__':
    setup_environment() 