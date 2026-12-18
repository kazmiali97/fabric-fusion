"""
Configuration for the Fabric Fusion application.
"""

from pathlib import Path
import os

from totodev.app_config_root_class import AppConfigRootClass


class PreConfigs(AppConfigRootClass):
    """Base configuration with directory setup."""
    
    def get_summary(self) -> dict:
        """Get a summary of important configuration values."""
        def safe_get(key: str, default: any) -> any:
            try:
                return getattr(self, key)
            except AttributeError:
                return default
                
        return {
            'Environment': self.__class__.__name__.replace('AppConfig', ''),
            'Debug Mode': safe_get('DEBUG', False),
            'Host': getattr(self, 'HOST', '0.0.0.0'),
            'Port': getattr(self, 'PORT', 5000),
            'Base URL': safe_get('BASE_URL', 'http://localhost:5000'),
            'Upload Folder': self["UPLOAD_FOLDER"],
            'Output Folder': self["OUTPUT_FOLDER"],
            'Log Directory': self["LOG_DIR"],
            'Database Directory': self["DB_DIR"],
            'SMTP Host': safe_get('SMTP_HOST', 'Not Configured'),
            'SMTP Port': safe_get('SMTP_PORT', 'Not Configured'),
            'SMTP TLS': safe_get('SMTP_USE_TLS', True),
            'Email From': safe_get('EMAIL_FROM', 'Not Configured'),
        }
    
    def PROJECT_ROOT(self) -> str:
        """Get the project root directory."""
        return os.getcwd()
    
    def PROJ_DIRS(self) -> dict[str, Path]:
        """Returns a dict of project directories."""
        root_dir = Path(self['PROJECT_ROOT'])
        
        # Default directories needed for the application
        dirs = {
            'uploads': root_dir / 'volatile' / 'uploads',
            'output': root_dir / 'volatile' / 'output',
            'logs': root_dir / 'volatile' / 'logs',
            'db': root_dir / 'volatile' / 'db',
            'pipes_working': root_dir / 'volatile' / 'pipes' / 'dated_working_dirs',
            'tmp': root_dir / 'volatile' / 'tmp',
            'magic_links': root_dir / 'src' / 'email_bot' / 'emails_magic_link',
        }
            
        return dirs
    
    def ensure_directories(self):
        """Ensure all required directories exist."""
        for dir_path in self['PROJ_DIRS'].values():
            dir_path.mkdir(parents=True, exist_ok=True)


class CommonAppConfig(PreConfigs):
    """Common configuration for all environments."""
    
    # Default admin user
    DEFAULT_ADMIN_EMAIL = "admin@example.com"
    
    # Server configuration
    HOST = "0.0.0.0"  # Listen on all interfaces
    PORT = 35469
    DEBUG = False
    # Dev/test-only fallback used when no env file or EXPECTED_KEYS applies (local runs, pytest).
    # Deployed configs (PROD/DEV*) declare FLASK_SECRET_KEY in EXPECTED_KEYS and source it from
    # the environment, so this literal is never used in a deployed environment.
    FLASK_SECRET_KEY = "dev-secret-key-change-in-production"
    # Login-bypass code for the /bypass-wp dev shortcut. Dev/test-only fallback;
    # deployed configs (PROD/DEV*) declare BYPASS_WP_CODE in EXPECTED_KEYS and source
    # it from the environment. An empty value disables the /bypass-wp route entirely.
    BYPASS_WP_CODE = "Demo-Bypass"
    BASE_URL =  "http://localhost:35469"
    CLI_TIMEOUT = 600
    
    # File upload configuration
    ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'webp', 'ai', 'eps', 'svg', 'pdf'}
    
    # File size limits (in bytes)
    MAX_FILE_SIZE_BYTES = 16 * 1024 * 1024  # 16MB
    MAX_IMAGE_FILE_SIZE_BYTES = 8 * 1024 * 1024  # 8MB for images specifically
    
    # Image resolution limits (in pixels)
    MODEL_MAX_WIDTH_PIXELS = 3000
    MODEL_MAX_HEIGHT_PIXELS = 3000
    SWATCH_MAX_WIDTH_PIXELS = 3000
    SWATCH_MAX_HEIGHT_PIXELS = 3000
    CAD_MAX_WIDTH_PIXELS = 3000
    CAD_MAX_HEIGHT_PIXELS = 3000
    
    # Minimum image dimensions (to prevent tiny images)
    MIN_IMAGE_WIDTH_PIXELS = 500
    MIN_IMAGE_HEIGHT_PIXELS = 500
    
    # Image processing configuration
    AUTO_RESIZE_GENERATED_IMAGES = True  # Automatically resize generated images to match model dimensions
    
    # Queue processing configuration
    ENABLE_QUEUE_MODE = True  # Enable/disable queue mode (set to False for immediate processing)
    MAX_CONCURRENT_WORKERS = 1  # Number of concurrent workers (1 for strict FIFO)
    QUEUE_POLL_INTERVAL = 0.5  # Seconds between queue checks when idle
    
    # Email configuration for magic links
    EMAIL_FROM = "noreply@example.com"  # Default sender address
    EMAIL_SUBJECT = "Your Fabric Fusion Login Link"
    EMAIL_BODY_TEMPLATE = """
    <!DOCTYPE html>
    <html>
      <body>
        <p>You requested a magic link to log in to Fabric Fusion — here it is:</p>
        <p><a href="{magic_link}" target="_blank">Click Here to Log In</a></p>
        <p>This link will expire in 30 minutes.</p>
        <p>If you didn't request this link, you can safely ignore this email.</p>
        <p>Thanks,<br>The Fabric Fusion Team</p>
      </body>
    </html>
    """
    
    # Primary SMTP configuration (using local Postfix server)
    # Try multiple host options for Docker compatibility
    _smtp_host = os.getenv("SMTP_HOST")
    if not _smtp_host:
        # Default fallback order: host.docker.internal -> localhost
        _smtp_host = "host.docker.internal"
    SMTP_HOST = _smtp_host
    SMTP_PORT = int(os.getenv("SMTP_PORT", "25"))
    SMTP_USE_TLS = False
    SMTP_USERNAME = None  # Not required for local Postfix
    SMTP_PASSWORD = None  # Not required for local Postfix
    USE_PRIMARY_SMTP = False  # Set to True to attempt primary SMTP before backup
    
    # Backup SMTP configuration (external SMTP service)
    SMTP_BACKUP_HOST = os.getenv("SMTP_BACKUP_HOST", "smtp.gmail.com")
    SMTP_BACKUP_PORT = int(os.getenv("SMTP_BACKUP_PORT", "587"))
    SMTP_BACKUP_USE_TLS = True
    SMTP_BACKUP_USERNAME = os.getenv("SMTP_BACKUP_USERNAME", "")
    SMTP_BACKUP_PASSWORD = os.getenv("SMTP_BACKUP_PASSWORD", "")
    
    # Email Bot Configuration
    EMAIL_BOT_ADDRESS = "noreply@example.com"  # Default email address for all communications
    MAX_WAIT_SECS = 30
    CHECK_FREQUENCY_SECONDS = 10
    RENEWAL_REMINDER_EML_RELPATH = "/app/src/email_bot/emails"
    DRAFT_EMAIL_EML_RELPATH = "/app/src/email_bot/emails_to_draft"
    FORWARD_EMAIL_EML_RELPATH = "/app/src/email_bot/emails_to_forward"
    REPLY_EMAIL_EML_RELPATH = "/app/src/email_bot/emails_to_reply"
    EMAIL_MAGIC_LINK_EML_RELPATH = "/app/src/email_bot/emails_magic_link"
    BLOCKED_EMAILS_FOR_SEND = []  # List of emails the bot is NOT allowed to send to. If empty, no restrictions.
    
    # AI Provider Configuration
    IMAGE_PROVIDER = "gemini"  # Options: "segmind", "gemini"
    ENABLE_IMAGE_CRITIQUE = False  # Requires LLM_O4_AZURE_PKD to be configured and reachable
    
    # Image Limits Configuration
    MAX_IMAGES_PER_USER_PER_DAY = 50  # Maximum images a user can generate per day
    MAX_TOTAL_IMAGES_PER_USER = 500  # Maximum total images a user can generate
    
    # Purging Service Configuration (output images and related DB entries only; runs on 1st of month)
    ENABLE_PURGING_SERVICE = True  # Enable/disable automatic purging
    PURGE_RUN_DAY_OF_MONTH = 1  # Day of month to run purge (1 = 1st)
    PURGE_RETENTION_DAYS = 30  # Keep output images and entries for this many days (1 month)
    
    # Email Usage Stats Configuration
    USAGE_STATS_EMAIL_RECIPIENTS = ["lead@example.com","dev1@example.org"]  # List of email addresses to receive usage stats
    
    # Frontend Usage Thresholds
    USAGE_CRITICAL_THRESHOLD = 5  # Show red warning when remaining images <= this
    USAGE_WARNING_THRESHOLD = 10  # Show yellow warning when remaining images <= this
    USAGE_TOTAL_CRITICAL_THRESHOLD = 50  # Show red warning for total remaining <= this
    USAGE_TOTAL_WARNING_THRESHOLD = 100  # Show yellow warning for total remaining <= this
    
    # Segmind API Configuration
    SEGMIND_API_URL = "https://api.segmind.com/workflows/678c9d596426baad7e539397-v4"
    
    # Gemini API Configuration
    # Image generation (must support image output). From list_gemini_models.py: gemini-3-pro-image-preview, gemini-2.5-flash-image, gemini-2.0-flash-exp-image-generation
    GEMINI_IMAGE_MODEL = "gemini-3.1-flash-image-preview"
    GEMINI_CONTENT_MODEL = "gemini-2.0-flash-exp"  # Fallback model for content generation
    
    def UPLOAD_FOLDER(self) -> str:
        """Get the upload folder path."""
        return str(self['PROJ_DIRS']['uploads'])
    
    def OUTPUT_FOLDER(self) -> str:
        """Get the output folder path."""
        return str(self['PROJ_DIRS']['output'])
    
    def LOG_DIR(self) -> str:
        """Get the log directory path."""
        return str(self['PROJ_DIRS']['logs'])
    
    def DB_DIR(self) -> str:
        """Get the database directory path."""
        return str(self['PROJ_DIRS']['db'])


class DevConfig(CommonAppConfig):
    """Development configuration."""
    DEBUG = True
    FLASK_ENV = 'development'
    BASE_URL = "http://localhost:35469"  # Match Docker port


class TestConfig(CommonAppConfig):
    """Test configuration."""
    DEBUG = False
    TESTING = True
    FLASK_ENV = 'testing'
    BASE_URL = "http://test.example.com"


class AppConfigPROD(DevConfig):
    """
    Production config. When ENV_LABEL=PROD (e.g. Dokploy), only these keys are required in os.environ.
    """
    EXPECTED_KEYS = ["BASE_URL", "FLASK_SECRET_KEY", "BYPASS_WP_CODE", "SMTP_CONFIG_PKD"]
    DEBUG = False
    DEFAULT_ADMIN_EMAIL = "dev1@example.org"
    # FLASK_SECRET_KEY is sourced from the environment (see EXPECTED_KEYS above);
    # no hardcoded literal so a missing key fails loudly instead of using a weak default.
    BASE_URL = "https://fabricfusion.example.com/"
    USE_PRIMARY_SMTP = True  # Use primary SMTP in production


class AppConfigDEVKAZMI(DevConfig):
    """
    Dev config (e.g. ENV_LABEL=DEVKAZMI). Only these keys are required in os.environ (Dokploy).
    """
    EXPECTED_KEYS = ["BASE_URL", "FLASK_SECRET_KEY", "BYPASS_WP_CODE", "SMTP_CONFIG_PKD"]
    DEBUG = True
    DEFAULT_ADMIN_EMAIL = "dev1@example.org"
    # FLASK_SECRET_KEY is sourced from the environment (see EXPECTED_KEYS above).
    USE_PRIMARY_SMTP = True  # Use primary SMTP in production


class AppConfigDEVAJM(DevConfig):
    """
    Dev config (e.g. ENV_LABEL=DEVAJM). Only these keys are required in os.environ (Dokploy).
    """
    EXPECTED_KEYS = ["BASE_URL", "FLASK_SECRET_KEY", "BYPASS_WP_CODE", "SMTP_CONFIG_PKD"]
    DEBUG = True
    DEFAULT_ADMIN_EMAIL = "dev2@example.com"
    # FLASK_SECRET_KEY is sourced from the environment (see EXPECTED_KEYS above).


class AppConfigDEVSHARED(DevConfig):
    """
    Dev/shared config (e.g. ENV_LABEL=DEVSHARED). Only these keys are required in os.environ (Dokploy).
    """
    EXPECTED_KEYS = ["BASE_URL", "FLASK_SECRET_KEY", "BYPASS_WP_CODE", "SMTP_CONFIG_PKD"]
    DEBUG = False
    DEFAULT_ADMIN_EMAIL = "dev1@example.org"
    # FLASK_SECRET_KEY is sourced from the environment (see EXPECTED_KEYS above).
    BASE_URL = "https://dev.fabricfusion.example.com"
