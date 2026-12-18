# ngrok Integration for Fabric Fusion Web App

This document describes the ngrok detection and integration features that have been implemented to improve the development experience when using ngrok for public access to the web app.

## Features Implemented

### 1. Startup Detection
The web server startup script (`start_web_server.py`) now automatically detects ngrok status and provides helpful feedback:

- **No ngrok running**: Warns that some APIs require public accessibility
- **ngrok on wrong port**: Warns about port mismatch and suggests correct command
- **ngrok on correct port**: Shows the public URL and warns about public accessibility

### 2. API Endpoint
A new API endpoint `/api/ngrok-status` provides programmatic access to ngrok status:

```bash
curl http://localhost:35469/api/ngrok-status
```

Returns JSON with:
- `ngrok_running`: Boolean indicating if ngrok is detected
- `port_match`: Boolean indicating if ngrok is forwarding to the correct port
- `public_url`: The ngrok public URL (if properly configured)
- `app_port`: The port the app is running on

### 3. Automatic base_url Detection
The CLI service now automatically detects and uses the ngrok URL when no `base_url` is provided:

- When `base_url` is explicitly provided, it uses that
- When `base_url` is `None`, it auto-detects ngrok URL
- Falls back to base64 encoding if no ngrok is available

## Usage Examples

### Starting the Server
```bash
python start_web_server.py
```

Example output:
```
🔧 Fabric Fusion Web Server Startup
==================================================
✅ Environment variables set:
   FLASK_ENV = development
   UNSECURED_LOGIN_EMAIL = lead@example.com

✅ Port 35469 is available

🔍 Checking ngrok status...
⚠️  ngrok not detected
   Some image processing APIs require public accessibility
   Consider running: ngrok http 35469

🚀 Starting web server...
   URL: http://127.0.0.1:35469
   Login with: lead@example.com
   Press Ctrl+C to stop

💡 Troubleshooting tips:
   - Try http://127.0.0.1:35469 instead of http://localhost:35469
   - Check if your browser is blocking local connections
   - Try a different browser (Safari, Chrome, Firefox)
   - Disable any VPN or proxy that might interfere
   - For public access, run: ngrok http 35469
```

### With ngrok Running
```bash
# Start ngrok
ngrok http 35469

# Start the server
python start_web_server.py
```

Example output:
```
🔍 Checking ngrok status...
✅ ngrok detected and properly configured
🌐 Public URL: https://abc123.ngrok-free.app
⚠️  WARNING: Site is publicly accessible!

🚀 Starting web server...
   URL: http://127.0.0.1:35469
   Public URL: https://abc123.ngrok-free.app
   Login with: lead@example.com
```

### API Status Check
```bash
curl http://localhost:35469/api/ngrok-status
```

Returns:
```json
{
  "ngrok_running": true,
  "port_match": true,
  "public_url": "https://abc123.ngrok-free.app",
  "app_port": 35469
}
```

## Implementation Details

### Files Modified

1. **`start_web_server.py`**
   - Added `detect_ngrok_status()` function
   - Added `check_ngrok_port_match()` function
   - Added `log_ngrok_status()` function
   - Integrated ngrok detection into startup process

2. **`src/web/app.py`**
   - Added `/api/ngrok-status` endpoint
   - Provides programmatic access to ngrok status

3. **`src/web/cli_service.py`**
   - Added `get_ngrok_url()` method
   - Modified `merge_swatch_batch()` to auto-detect ngrok URL
   - Automatic base_url configuration when ngrok is available

### Dependencies
- `requests>=2.32.4` (already included in project dependencies)

## Testing

Run the test script to verify functionality:
```bash
python test_ngrok_detection.py
```

This script will guide you through testing different ngrok scenarios.

## Benefits

1. **Proactive Configuration**: Catches issues before they become problems
2. **Clear Guidance**: Tells developers exactly what to do
3. **Safety Warnings**: Alerts about public accessibility
4. **Automatic Configuration**: Uses ngrok URL when available
5. **API Access**: Programmatic status checking for integration

## Security Considerations

- ngrok status is only checked in development mode
- Public accessibility warnings are prominently displayed
- The unsecured login bypass should be disabled in production
- Consider additional security measures when using ngrok in production 