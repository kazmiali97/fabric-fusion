#!/usr/bin/env python3
"""
Launch script for the Fabric Fusion web application.
"""

import os
import sys
import socket
import requests
import time
import signal
import atexit
from pathlib import Path

# Add src to Python path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root / 'src'))

# Import configuration after setting up path
from src.config_apply import CONFIG

def check_port(host, port):
    """Check if a port is available."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(1)
            result = s.connect_ex((host, port))
            return result != 0  # True if port is available
    except:
        return False

def wait_for_port_release(host, port, max_wait=10):
    """Wait for a port to become available with timeout."""
    start_time = time.time()
    while time.time() - start_time < max_wait:
        if check_port(host, port):
            return True
        time.sleep(0.5)
    return False

def cleanup_port(host, port):
    """Attempt to clean up processes using the port."""
    try:
        # Find processes using the port
        import subprocess
        result = subprocess.run(['lsof', '-ti', f':{port}'], 
                              capture_output=True, text=True)
        if result.stdout.strip():
            pids = result.stdout.strip().split('\n')
            for pid in pids:
                if pid.strip():
                    try:
                        subprocess.run(['kill', '-TERM', pid.strip()], 
                                     capture_output=True)
                    except:
                        pass
            time.sleep(1)  # Give processes time to terminate
            return True
    except:
        pass
    return False

def detect_ngrok_status():
    """Check if ngrok is running and get tunnel info."""
    try:
        response = requests.get('http://localhost:4040/api/tunnels', timeout=2)
        if response.status_code == 200:
            data = response.json()
            return data.get('tunnels', [])
        return None
    except:
        return None

def check_ngrok_port_match(app_port, ngrok_tunnels):
    """Check if ngrok is forwarding to the correct port."""
    for tunnel in ngrok_tunnels:
        addr = tunnel.get('config', {}).get('addr', '')
        # Parse "http://localhost:35469" to get port
        if f':{app_port}' in addr:
            return True, tunnel.get('public_url')
    return False, None

def log_ngrok_status(app_port):
    """Log ngrok status during app startup."""
    tunnels = detect_ngrok_status()
    
    if not tunnels:
        return None
    
    port_match, public_url = check_ngrok_port_match(app_port, tunnels)
    
    if not port_match:
        return None
    
    return public_url

# Global variable to track if we're in a restart
_is_restart = False

def handle_restart():
    """Handle Flask debug mode restarts more gracefully."""
    global _is_restart
    if _is_restart:
        time.sleep(1)  # Brief pause to allow port release
    _is_restart = True

# Set development convenience environment variables
# Since run_web_app.py is only used for dev/test scenarios, we set a default unsecured login email
# This makes testing easier without requiring manual environment variable setup
if not os.environ.get('UNSECURED_LOGIN_EMAIL'):
    os.environ['UNSECURED_LOGIN_EMAIL'] = 'test@fakemail.com'

# Get configuration and ensure directories exist
CONFIG.ensure_directories()

if __name__ == '__main__':
    from src.web.app import app
    
    # Enhanced port checking with cleanup and retry logic
    port_available = check_port(CONFIG.HOST, CONFIG.PORT)
    
    if not port_available:
        # Try to clean up the port
        if cleanup_port(CONFIG.HOST, CONFIG.PORT):
            # Wait for port to be released
            if not wait_for_port_release(CONFIG.HOST, CONFIG.PORT):
                sys.exit(1)
        else:
            sys.exit(1)
    
    # Check ngrok status
    ngrok_url = log_ngrok_status(CONFIG.PORT)
    
    # Register cleanup handler for graceful shutdown
    def cleanup_on_exit():
        cleanup_port(CONFIG.HOST, CONFIG.PORT)
    
    atexit.register(cleanup_on_exit)
    
    try:
        # Handle Flask restarts more gracefully
        if CONFIG.DEBUG:
            # Set up signal handler for restarts
            original_sigterm = signal.getsignal(signal.SIGTERM)
            def restart_handler(signum, frame):
                handle_restart()
                if original_sigterm:
                    original_sigterm(signum, frame)
            signal.signal(signal.SIGTERM, restart_handler)
        
        app.run(debug=CONFIG.DEBUG, host=CONFIG.HOST, port=CONFIG.PORT, use_reloader=False)
    except KeyboardInterrupt:
        pass
    except Exception as e:
        sys.exit(1)