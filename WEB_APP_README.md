# Fabric Fusion Web Application

A Flask-based web application for the AcmeApparel Fabric Fusion project that provides a user-friendly interface for creating and managing AI-powered image generation batch jobs.

## Overview

This web application implements the UI design from `notebooks/scope/REQ_UI_PROTO.html` and uses the MCP (Model Context Protocol) server via stdio for actual image processing. Users can upload model and swatch images, create batch jobs, and monitor processing in real-time.

## Features

### 🔐 Authentication
- Simple email-based login (demo authentication)
- Session management
- User-specific job tracking

### 📊 Dashboard
- Real-time statistics (today, week, month image generation counts)
- Recent batch jobs with live status updates
- Auto-refreshing job status indicators

### 🎨 Batch Job Management
- **Create New Batches**: Upload model and swatch images with drag-and-drop
- **Processing Instructions**: Specify custom garment instructions
- **Quantity Control**: Generate 1-10 images per batch
- **Auto-naming**: Smart batch naming based on uploaded files

### 🖼️ Results Management
- **Image Gallery**: Grid view of generated images
- **Lightbox Viewing**: Full-screen image preview
- **Favorites System**: Mark and filter favorite images
- **Download Options**: Individual or batch downloads
- **Generate More**: Add additional images to completed batches

### ⚡ Real-time Updates
- Auto-refreshing job status (pending → running → completed/failed)
- Progress indicators with percentage completion
- Live image gallery updates as generation completes

### 📱 Responsive Design
- Mobile-friendly interface using Tailwind CSS
- Modern UI with Inter font and Font Awesome icons
- Consistent styling matching the original prototype

## Quick Start

### 1. Install Dependencies
```bash
# Using uv (recommended)
uv sync

# Or using pip
pip install -r requirements.txt
```

### 2. Start the Application
```bash
# Using the launcher script (recommended)
python run_web_app.py

# Or directly
python src/web/app.py
```

### 3. Access the Application
Open your browser and navigate to: **http://localhost:5000**

### 4. Login
Enter any email address to login (demo authentication)

## Architecture

### Component Overview
```
src/web/
├── app.py              # Flask application with routes and APIs
├── mcp_service.py      # MCP server communication via stdio
├── batch_manager.py    # In-memory job management and status tracking
└── templates/          # Jinja2 HTML templates
    ├── base.html       # Base template with common layout
    ├── login.html      # Authentication page
    ├── dashboard.html  # Main dashboard with job overview
    ├── new_batch.html  # Batch creation form with file uploads
    ├── review_results.html # Generated images gallery
    ├── history.html    # Complete job history table
    └── 404.html        # Error page
```

### Data Flow
1. **User uploads images** → Saved to `volatile/uploads/`
2. **Batch creation** → Job stored in `BatchManager` memory
3. **Processing starts** → `MCPService` communicates with MCP server via stdio
4. **Images generated** → Saved to `volatile/output/`
5. **Results displayed** → Real-time updates via AJAX polling

### MCP Integration
The web application communicates with the MCP server using JSON-RPC over stdio:
- **Async processing**: Batch jobs run in background threads
- **Status tracking**: Real-time job progress monitoring
- **Error handling**: Comprehensive error capture and display
- **Testing mode**: Supports `fake_` model images for fast testing

## API Endpoints

### Web Routes
- `GET /` - Redirect to dashboard or login
- `GET /login` - Authentication page
- `POST /login` - Process login
- `GET /logout` - Logout and clear session
- `GET /dashboard` - Main dashboard
- `GET /new-batch` - Batch creation form
- `GET /history` - Job history table
- `GET /review-results/<batch_id>` - Results page for specific batch

### REST API
- `POST /api/upload` - File upload endpoint
- `POST /api/create-batch` - Create new batch job
- `GET /api/batch/<batch_id>/status` - Get job status
- `POST /api/batch/<batch_id>/toggle-favorite` - Toggle image favorite
- `POST /api/batch/<batch_id>/retry` - Retry failed batch
- `POST /api/batch/<batch_id>/generate-more` - Generate additional images

### Static Files
- `GET /uploads/<filename>` - Serve uploaded images
- `GET /output/<filename>` - Serve generated images

## Configuration

### Environment Variables
- `LOG_DIR` - Directory for SQLite database and logs (default: `volatile/logs`)
- `FLASK_SECRET_KEY` - Flask session secret key (default: development key)

### File Storage
- **Uploads**: `volatile/uploads/` - User-uploaded model and swatch images
- **Output**: `volatile/output/` - Generated images from MCP server
- **Logs**: `volatile/logs/` - SQLite database and application logs

### Application Settings
- **Max file size**: 16MB per upload
- **Allowed formats**: PNG, JPG, JPEG, GIF, WebP
- **Session timeout**: Browser session (closes on browser exit)
- **Auto-refresh**: 5 seconds for dashboard, 3 seconds for results page

## Development

### Testing
```bash
# Run the test suite
uv run python test_web_app.py

# Run specific tests
python -m pytest tests/
```

### Running in Development Mode
```bash
# Enable debug mode and auto-reload
FLASK_ENV=development python run_web_app.py
```

### Code Structure
The application follows Flask best practices:
- **Blueprints**: Could be added for larger applications
- **Templates**: Jinja2 with template inheritance
- **Static files**: Served via Flask in development
- **Error handling**: Custom error pages and API error responses

## Production Deployment

### WSGI Server
```bash
# Using Gunicorn
pip install gunicorn
gunicorn --bind 0.0.0.0:5000 --chdir src/web app:app

# Using uWSGI
pip install uwsgi
uwsgi --http :5000 --module src.web.app:app
```

### Environment Setup
```bash
export FLASK_SECRET_KEY="your-production-secret-key"
export LOG_DIR="/var/log/fabric-fusion"
export FLASK_ENV="production"
```

### Nginx Configuration
```nginx
server {
    listen 80;
    server_name your-domain.com;
    
    location / {
        proxy_pass http://127.0.0.1:5000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
    
    location /uploads/ {
        alias /path/to/volatile/uploads/;
    }
    
    location /output/ {
        alias /path/to/volatile/output/;
    }
}
```

## Troubleshooting

### Common Issues

**Import Errors**
```bash
# Ensure dependencies are installed
uv sync
# Or
pip install flask werkzeug jinja2
```

**File Upload Issues**
```bash
# Check directory permissions
mkdir -p volatile/uploads volatile/output volatile/logs
chmod 755 volatile/uploads volatile/output volatile/logs
```

**MCP Server Connection**
```bash
# Verify MCP server works
python run_mcp_server.py
# Test with client
python mcp_client.py merge_swatch --help
```

**Database Issues**
```bash
# Set LOG_DIR environment variable
export LOG_DIR=/path/to/logs
# Ensure directory exists and is writable
mkdir -p $LOG_DIR
```

### Logging
Application logs are stored in:
- **Flask logs**: Console output in development
- **MCP logs**: Via `SwatchLogger` in SQLite database
- **Error logs**: Flask error handling with custom error pages

## Contributing

1. Follow the existing code style (Black, isort)
2. Add tests for new features
3. Update documentation for API changes
4. Test with both real and fake images
5. Ensure responsive design works on mobile

## License

This web application is part of the AcmeApparel Fabric Fusion project.