# fabric-fusion
Acme Apparel Fabric Fusion Project - AI-Powered Image Processing Web App

## High Level Project Overview
- **Client:** [Acme Apparel](https://acmeapparel.example.com/)
- **Scope of Work:** [July 14 signed Scope of Work extract](notebooks/scope/REQ_SOW.md)
- **Scoping Docs:** [see bundle of REQ docs](notebooks/scope/readme-scope.md)
- **Oversimplified Scope:** Build a web app in Python that uses AI to take an image of a fashion model wearing a piece of clothing and another image containing a swatch of a fabric pattern. Generate new images that combine the images so that the model appears to be wearing clothing made from the swatch's fabric pattern.
- **General Scale:** This project is intended to be a quick and inexpensive tool used internally by selected client staff.
- **Financial Goal:** Generate good quality images at a token cost of less than 40 cents per image.
- **Hosting:** Application is to be hosted and managed by Northwind Studio.
    - Hosted on the Azure **client-small-shared-02**, small shared server (20.57.131.112)
    - fabricfusion.example.com
    - install at `/opt/fabricfusion.example.com`

## Background / Context

- A prototype was conducted to verify that this could be done with AI image models. Results showed that sometimes the resulting image was not good, so it's assumed that multiple generations will be required to get an acceptable merged image.

## Tech and Platforms
**AI Providers:** 
- **Segmind API** - Primary image generation service for fabric pattern merging
- **Google Gemini** - Alternative AI provider for image generation and analysis
- **Azure OpenAI** - For LLM inference and content generation

## Code Organization

The code consists of several major functional components:
- **Web App** - Flask-based user interface for batch job management
- **Image Processing Core** - Handles AI API calls and image manipulation
- **Email Bot** - Manages magic link authentication and email notifications
- **Queue Manager** - Background job processing and status tracking
- **CLI Service** - Command-line interface for direct image processing

## Prerequisites

### System Requirements
- **Python 3.11+** (required)
- **Package manager** pip
- **Docker** For containerized deployment

### Required API Keys and Services

#### 1. Image Generation APIs (Choose One)
**Option A: Segmind API (Recommended)**
- `SEGMIND_API_KEY` - Your Segmind API key
- API Endpoint: `https://api.segmind.com/workflows/678c9d596426baad7e539397-v4`

**Option B: Google Gemini API**
- `GEMINI_API_KEY` - Your Google AI Studio API key
- Models: `gemini-2.0-flash-exp` (image generation and content)

#### 2. LLM Services (Optional)
**Azure OpenAI (for advanced features)**
- `LLM_O4_AZURE_PKD` - Packed configuration string with Azure OpenAI details
- `AZURE_OPENAI_API_KEY` - Azure OpenAI API key
- `AZURE_OPENAI_RESOURCE` - Azure resource name
- `AZURE_OPENAI_DALLE_DEPLOYMENT` - DALL-E deployment name

#### 3. Email Services (Required for Production)
**SMTP Configuration**
- `SMTP_CONFIG_PKD` - Packed configuration string with SMTP details:
  - `smtp_server` - SMTP server hostname
  - `smtp_port` - SMTP port (usually 587 or 465)
  - `email_address` - Sender email address
  - `password` - Email password or app password

**Microsoft Graph API (Alternative)**
- `MICROSOFT_APP_ID` - Microsoft application ID
- `MICROSOFT_APP_PASSWORD` - Microsoft application password

#### 4. Application Configuration
- `FLASK_SECRET_KEY` - Secure random string for Flask sessions
- `UNSECURED_LOGIN_EMAIL` - Development email for testing (optional)

## Installation and Setup

### 1. Clone and Install Dependencies

```bash
# Clone the repository
git clone <repository-url>
cd fabric-fusion

# Install dependencies using uv (recommended)
uv sync

# Or using pip
pip install -e .
```

### 2. Environment Configuration

The application uses a sophisticated configuration system that supports multiple environments:

#### Option A: Environment Variables (Recommended)
Create a configuration file following the pattern `config._YOUR_ENV_NAME_.sh`:

```bash
# Example: config._DEV_ENV_.sh
export GEMINI_API_KEY="your-gemini-api-key-here"
export SEGMIND_API_KEY="your-segmind-api-key-here"
export FLASK_SECRET_KEY="your-secure-secret-key-here"

# SMTP Configuration (packed format)
export SMTP_CONFIG_PKD="|smtp_server=smtp.gmail.com|smtp_port=587|email_address=your-email@gmail.com|password=your-app-password|"

# Azure OpenAI (if using)
export LLM_O4_AZURE_PKD="|Protocol=azure|api_base=https://your-resource.openai.azure.com/|api_key=your-api-key|deployment_name=your-deployment|api_version=2025-01-01-preview|"
export AZURE_OPENAI_API_KEY="your-azure-openai-key"
export AZURE_OPENAI_RESOURCE="your-resource-name"
export AZURE_OPENAI_DALLE_DEPLOYMENT="your-dalle-deployment"
```

#### Option B: Direct Environment Variables
```bash
export GEMINI_API_KEY="your-api-key"
export SEGMIND_API_KEY="your-api-key"
export FLASK_SECRET_KEY="your-secret-key"
export IMAGE_PROVIDER="gemini"  # or "segmind"
```

### 3. Directory Setup

The application will automatically create required directories, but you can pre-create them:

```bash
mkdir -p volatile/{uploads,output,logs,db,tmp}
mkdir -p src/email_bot/{emails,emails_magic_link,emails_to_draft,emails_to_forward,emails_to_reply}
```

### 4. Database Initialization

```bash
# Initialize user database
python developer_tool.py create-user admin@example.com --role admin
```

## Running the Application

### Development Mode

```bash
# Start the web application
python run_web_app.py

# The application will be available at:
# http://localhost:35469
```

### Production Mode (Docker)

```bash
# Build and run with Docker Compose
docker-compose up --build

# Or build and run manually
docker build -t fabric-fusion .
docker run -p 35469:35469 --env-file config._PROD_ENV_.sh fabric-fusion
```

### Background Services

The application includes several background services:

```bash
# Email bot (runs automatically with the web app)
python src/email_bot/email_bot.py

# Queue manager (runs automatically with the web app)
# Purging service (runs automatically with the web app)
```

## Configuration Details

### Image Processing Configuration

```python
# In src/config.py or environment variables
IMAGE_PROVIDER = "gemini"  # or "segmind"
MODEL_MAX_WIDTH_PIXELS = 1600
MODEL_MAX_HEIGHT_PIXELS = 1600
SWATCH_MAX_WIDTH_PIXELS = 1600
SWATCH_MAX_HEIGHT_PIXELS = 1600
AUTO_RESIZE_GENERATED_IMAGES = True
```

### Queue and Performance Settings

```python
ENABLE_QUEUE_MODE = True
MAX_CONCURRENT_WORKERS = 1
QUEUE_POLL_INTERVAL = 2
CLI_TIMEOUT = 600  # 10 minutes
```

### Usage Limits

```python
MAX_IMAGES_PER_USER_PER_DAY = 50
MAX_TOTAL_IMAGES_PER_USER = 100
```

### Email Configuration

```python
EMAIL_FROM = "no-reply@example.com"
EMAIL_SUBJECT = "Your Fabric Fusion Login Link"
SMTP_HOST = "smtp.example.com"
SMTP_PORT = 587
SMTP_USE_TLS = True
```

## Development and Testing

### Developer Administration Tool

The project includes a powerful `developer_tool.py` for administrative tasks:

```bash
# Safe operations (work in any environment)
python developer_tool.py show-config       # Display all configuration
python developer_tool.py health-check      # Run application diagnostics
python developer_tool.py db-stats         # Show database statistics
python developer_tool.py create-user admin@example.com --role admin

# Destructive operations (development only)
python developer_tool.py reset-all        # Reset all databases
python developer_tool.py cleanup          # Clean temporary files

# Production override (DANGEROUS - requires today's date + confirmation)
python developer_tool.py reset-all --allow-risky 2025-01-03
```

### Testing

```bash
# Run the test suite
uv run pytest tests/

# Run specific tests
python -m pytest tests/test_web_app.py
python -m pytest tests/test_image_processing.py
```

### ngrok Integration (Development)

For public access during development:

```bash
# Install ngrok
# Start ngrok tunnel
ngrok http 35469

# Start the application
python run_web_app.py
```

The application will automatically detect ngrok and use the public URL for image processing APIs.

## API Usage

### Web Interface
- **Dashboard**: `http://localhost:35469/dashboard`
- **Create Batch**: `http://localhost:35469/new-batch`
- **View Results**: `http://localhost:35469/review-results/<batch_id>`

### REST API Endpoints
- `POST /api/upload` - File upload
- `POST /api/create-batch` - Create new batch job
- `GET /api/batch/<batch_id>/status` - Get job status
- `GET /api/ngrok-status` - Check ngrok status
- `GET /api/send-usage-stats-now?email=<email>` - Manually trigger monthly usage stats email (admin only, see below)

### Monthly Usage Statistics Email

The application automatically sends monthly email reports with image generation usage statistics to configured recipients. This feature allows Northwind Studio to monitor image generation usage for billing purposes without requiring login access to the dashboard.

**Automatic Scheduling:**
- Emails are automatically sent on the 1st day of each month at 6:00 AM Pacific Time
- The system uses APScheduler integrated into the server process

**Configuration:**
Recipients are configured in `src/config.py` in the `CommonAppConfig` class:

```python
USAGE_STATS_EMAIL_RECIPIENTS = ["lead@example.com"]  # List of email addresses to receive usage stats
```

You can add multiple recipients by including additional email addresses in the list.

**Manual Testing:**
To manually trigger the usage stats email for testing, use the admin endpoint:

```
GET /api/send-usage-stats-now?email=yourname@example.com
```

Or for testing from the software development partner:

```
GET /api/send-usage-stats-now?email=yourname@example.org
```

**Requirements:**
- Must be logged in as an admin user
- Email parameter must end with `@example.com` or `@example.org`
- The email will be sent to the email address provided in the URL parameter (not the configured recipients in `USAGE_STATS_EMAIL_RECIPIENTS`)

**Email Content:**
The email includes:
- Report generation timestamp (Pacific Time)
- Monthly image generation counts for the past 14 months plus current month
- Data displayed in reverse chronological order (most recent first)
- USA numeric formatting (comma separators)
- All months included, even those with zero counts

### CLI Usage

```bash
# Direct image processing
python -m src.web.cli_service merge_swatch \
  --model-image path/to/model.jpg \
  --swatch-image path/to/swatch.jpg \
  --garment-type "polo shirt" \
  --output-dir ./output
```

## Troubleshooting

### Common Issues

**API Key Errors**
```bash
# Check if API keys are set
python developer_tool.py show-config

# Verify API key format
echo $GEMINI_API_KEY
echo $SEGMIND_API_KEY
```

**Port Already in Use**
```bash
# Kill processes using port 35469
python kill_port.py 35469

# Or manually
lsof -ti:35469 | xargs kill -9
```

**Email Configuration Issues**
```bash
# Test SMTP configuration
python -c "
import smtplib
from email.mime.text import MIMEText
# Test your SMTP settings here
"
```

**Database Issues**
```bash
# Reset databases (development only)
python developer_tool.py reset-all

# Check database status
python developer_tool.py db-stats
```

### Logs and Debugging

```bash
# View application logs
tail -f volatile/logs/web_app.log

# Check database logs
sqlite3 volatile/logs/fabric_fusion_server_logs.sqlite "SELECT * FROM logs ORDER BY timestamp DESC LIMIT 10;"

# Health check
python developer_tool.py health-check
```

## Security Considerations

### Production Deployment
- Change `FLASK_SECRET_KEY` to a secure random string
- Use HTTPS in production
- Configure proper SMTP authentication
- Set up proper firewall rules
- Regular security updates

### API Key Management
- Never commit API keys to version control
- Use environment-specific configuration files
- Rotate API keys regularly
- Monitor API usage and costs

## Support and Documentation

- **Web App Documentation**: [WEB_APP_README.md](WEB_APP_README.md)
- **Image Size Validation**: [IMAGE_SIZE_VALIDATION.md](IMAGE_SIZE_VALIDATION.md)
- **Testing Suggestions**: [testing_suggestions.md](testing_suggestions.md)
- **One-liner Usage**: [ONE_LINER_USAGE.md](ONE_LINER_USAGE.md)

## Deployments
### DEVSHARED

- DOMAIN: https://dev.fabricfusion.example.com/
- Server IP: 172.190.159.225
- Server Directory: /opt/fabric-fusion/

### PRODUCTION
TBD
