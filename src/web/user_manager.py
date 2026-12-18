"""
SQLite-based user management with magic link authentication for the Fabric Fusion web application.
"""

import os
import secrets
import sqlite3
from contextlib import contextmanager
import smtplib
from datetime import datetime, timedelta
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from pathlib import Path
from typing import Dict, Any, Optional, List
from urllib.parse import urlencode

from src.config_apply import CONFIG
from totodev.dbjig import DbJig
from totodev.logger import MyLogger

# Initialize logger
logger = MyLogger.shared_logger()

class User:
    """User model with magic link authentication support."""
    
    def __init__(self, email: str, is_admin: bool = False, created_at: str = None, 
                 last_login: str = None, is_active: bool = True, 
                 magic_link_token: str = None, magic_link_expiry: str = None):
        self.email = email
        self.is_admin = is_admin
        self.created_at = created_at or datetime.utcnow().isoformat()
        self.last_login = datetime.fromisoformat(last_login) if last_login else None
        self.is_active = is_active
        self.magic_link_token = magic_link_token
        self.magic_link_expiry = datetime.fromisoformat(magic_link_expiry) if magic_link_expiry else None
    
    @property
    def role(self) -> str:
        """Get user role based on is_admin flag."""
        return "admin" if self.is_admin else "user"

    def to_dict(self) -> Dict[str, Any]:
        """Convert user to dictionary."""
        return {
            'email': self.email,
            'is_admin': self.is_admin,
            'role': self.role,
            'created_at': self.created_at,
            'last_login': self.last_login.isoformat() if self.last_login else None,
            'is_active': self.is_active,
            'magic_link_token': self.magic_link_token,
            'magic_link_expiry': self.magic_link_expiry.isoformat() if self.magic_link_expiry else None
        }
    
    @classmethod
    def from_db_row(cls, row: sqlite3.Row) -> 'User':
        """Create user from database row."""
        return cls(
            email=row['email'],
            is_admin=bool(row['is_admin']),
            created_at=row['created_at'],
            last_login=row['last_login'],
            is_active=bool(row['is_active']),
            magic_link_token=row['magic_link_token'],
            magic_link_expiry=row['magic_link_expiry']
        )


class UserManager:
    """SQLite-based user management with magic link authentication."""
    
    def __init__(self):
        """Initialize user manager."""
        self.config = CONFIG
        self.db_path = Path(self.config["DB_DIR"]) / 'image_processing.sqlite3'
        self.db_path.parent.mkdir(parents=True, exist_ok=True)  
        
        # Initialize database using dbjig
        self.dbjig = DbJig(
            db_file=str(self.db_path),
            loadsources=[str(Path(__file__).parent.parent / 'image_processing')]
        )
        logger.info(f"Initializing users database at: {self.db_path}")
        logger.info(f"Looking for migrations in: {Path(__file__).parent.parent / 'users'}")
        try:
            self.dbjig.upgrade(None)
            logger.info("✅ Users database initialized successfully")
            
            # Create default admin user if it doesn't exist
            default_admin = self.get_user(self.config.DEFAULT_ADMIN_EMAIL)
            if not default_admin:
                logger.info(f"Creating default admin user: {self.config.DEFAULT_ADMIN_EMAIL}")
                self.create_user(self.config.DEFAULT_ADMIN_EMAIL, is_admin=True)
                logger.info("✅ Default admin user created successfully")
            
        except Exception as e:
            logger.info(f"❌ Failed to initialize users database: {e}")
            raise
        
        # Configure magic link settings
        self.magic_link_expiry_minutes = 30  # Magic links expire after 30 minutes
        
    def _parse_pkd_config(self, pkd_value: str) -> dict:
        """Parse a PKD (Packed) configuration string into a dictionary."""
        if not pkd_value:
            return {}
        
        try:
            # Split by | and filter out empty strings
            parts = [p for p in pkd_value.split("|") if p]
            return {k: v for k, v in (part.split("=") for part in parts)}
        except Exception:
            return {}
        
    @contextmanager
    def _get_db(self):
        """Context manager yielding a database connection that commits on success and always closes."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
        
    def _generate_magic_link(self, email: str) -> str:
        """Generate a magic link token and URL for the given email."""
        token = secrets.token_urlsafe(32)
        expiry = datetime.utcnow() + timedelta(minutes=self.magic_link_expiry_minutes)
        
        with self._get_db() as conn:
            conn.execute("""
                UPDATE users 
                SET magic_link_token = ?, magic_link_expiry = ? 
                WHERE email = ?
            """, (token, expiry.isoformat(), email.lower()))
        
        # Generate magic link URL
        params = urlencode({'token': token, 'email': email})
        magic_link = f"{self.config.BASE_URL}/login/verify?{params}"
        logger.info(f"Generated magic link: {magic_link}")  # Debug print
        return magic_link
        
    def _send_magic_link_email(self, email: str, magic_link: str):
        """Send magic link email to user."""
        msg = MIMEMultipart('alternative')
        msg['Subject'] = 'Login to Fabric Fusion'
        msg['From'] = self.config.EMAIL_FROM
        msg['To'] = email
        
        text = f"""
        Click the following link to log in to Fabric Fusion:
        {magic_link}
        
        This link will expire in {self.magic_link_expiry_minutes} minutes.
        If you didn't request this login link, please ignore this email.
        """
        
        html = f"""
        <html>
          <body>
            <p>Click the following link to log in to Fabric Fusion:</p>
            <p><a href="{magic_link}">{magic_link}</a></p>
            <p>This link will expire in {self.magic_link_expiry_minutes} minutes.</p>
            <p>If you didn't request this login link, please ignore this email.</p>
          </body>
        </html>
        """
        
        msg.attach(MIMEText(text, 'plain'))
        msg.attach(MIMEText(html, 'html'))
        
        # Try primary SMTP (Postfix) first if enabled
        if getattr(self.config, 'USE_PRIMARY_SMTP', False):
            smtp_hosts = [self.config.SMTP_HOST]
            if self.config.SMTP_HOST == "host.docker.internal":
                smtp_hosts.extend(["172.17.0.1", "localhost"])  # Docker bridge IP and localhost fallback
            elif self.config.SMTP_HOST == "localhost":
                smtp_hosts.extend(["127.0.0.1"])  # Try IP address
            
            last_error = None
            for host in smtp_hosts:
                try:
                    logger.info(f"Attempting to connect to primary SMTP server at {host}:{self.config.SMTP_PORT}")
                    with smtplib.SMTP(host, self.config.SMTP_PORT) as server:
                        server.send_message(msg)
                        logger.info(f"Email sent successfully to {email} via primary SMTP ({host})")
                        return  # Success, exit the function
                except Exception as e:
                    last_error = e
                    logger.warning(f"Failed to connect to primary SMTP {host}:{self.config.SMTP_PORT} - {str(e)}")
                    continue
            
            # If primary SMTP failed, try backup SMTP using SMTP_CONFIG_PKD
            logger.warning("Primary SMTP failed, attempting backup SMTP...")
        else:
            logger.info("Primary SMTP disabled, using backup SMTP...")
        
        # Try backup SMTP using SMTP_CONFIG_PKD
        try:
            # Try to get backup SMTP from SMTP_CONFIG_PKD
            smtp_config_pkd = os.getenv("SMTP_CONFIG_PKD", "")
            if smtp_config_pkd:
                backup_config = self._parse_pkd_config(smtp_config_pkd)
                if backup_config.get("smtp_server") and backup_config.get("password"):
                    smtp_server = backup_config["smtp_server"]
                    smtp_port = int(backup_config.get("smtp_port", "465"))
                    email_address = backup_config.get("email_address", "noreply@example.com")
                    password = backup_config["password"]
                    
                    logger.info(f"Attempting to connect to backup SMTP server at {smtp_server}:{smtp_port}")
                    
                    # Set proper From and Sender fields
                    msg['From'] = "noreply@example.com"
                    msg['Sender'] = "Fabric Fusion"
                    
                    # Try to use Mailgun's SMTP with proper envelope sender
                    with smtplib.SMTP_SSL(smtp_server, smtp_port) as server:
                        server.login(email_address, password)
                        # Use the authenticated email as envelope sender
                        server.send_message(msg, from_addr=email_address, to_addrs=[email])
                        logger.info(f"Email sent successfully to {email} via backup SMTP ({smtp_server})")
                        return
                else:
                    logger.error("Backup SMTP_CONFIG_PKD missing required fields (smtp_server or password)")
                    if not last_error:
                        last_error = Exception("Backup SMTP_CONFIG_PKD missing required fields")
            else:
                logger.error("SMTP_CONFIG_PKD not found in environment")
                if not last_error:
                    last_error = Exception("SMTP_CONFIG_PKD not found in environment")
        except Exception as e:
            logger.error(f"Backup SMTP also failed: {str(e)}")
            last_error = e
        
        # If we get here, both primary and backup failed
        logger.error(f"Failed to send email to {email} - both primary and backup SMTP failed")
        if last_error:
            raise last_error
        else:
            raise Exception("Failed to send email: both primary and backup SMTP failed, but no error was captured")

    def get_user(self, email: str) -> Optional[User]:
        """Get user by email."""
        with self._get_db() as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE email = ?", 
                (email.lower(),)
            ).fetchone()
            
            if row:
                return User.from_db_row(row)
        return None
    
    def create_user(self, email: str, is_admin: bool = False, is_active: bool = True) -> User:
        """Create a new user."""
        email_lower = email.lower()
        now = datetime.utcnow().isoformat()
        
        with self._get_db() as conn:
            try:
                conn.execute("""
                    INSERT INTO users (email, is_admin, is_active, created_at)
                    VALUES (?, ?, ?, ?)
                """, (email_lower, is_admin, is_active, now))
            except sqlite3.IntegrityError:
                # User already exists, raise an error
                raise ValueError(f"User with email {email} already exists")
        
        return self.get_user(email_lower)
    
    def update_last_login(self, email: str):
        """Update user's last login time."""
        with self._get_db() as conn:
            conn.execute("""
                UPDATE users 
                SET last_login = ? 
                WHERE email = ?
            """, (datetime.utcnow().isoformat(), email.lower()))
    
    def list_users(self) -> List[User]:
        """List all users."""
        with self._get_db() as conn:
            rows = conn.execute("SELECT * FROM users").fetchall()
            return [User.from_db_row(row) for row in rows]
    
    def get_all_users(self) -> List[User]:
        """Get all users - alias for list_users."""
        return self.list_users()
    
    def update_user(self, email: str, is_admin: bool = None, is_active: bool = None) -> Optional[User]:
        """Update user information."""
        updates = []
        params = []
        
        if is_admin is not None:
            updates.append("is_admin = ?")
            params.append(is_admin)
        if is_active is not None:
            updates.append("is_active = ?")
            params.append(is_active)
            
        if not updates:
            return self.get_user(email)
            
        params.append(email.lower())
        
        with self._get_db() as conn:
            conn.execute(f"""
                UPDATE users 
                SET {', '.join(updates)}
                WHERE email = ?
            """, params)
            
        return self.get_user(email)
    

    def request_magic_link(self, email: str) -> bool:
        """
        Request a magic link for login.
        Returns True if magic link was sent, False otherwise.
        """
        user = self.get_user(email)
        if not user:
            logger.warning(f"Magic link request failed: user {email} does not exist")
            return False
        elif not user.is_active:
            logger.warning(f"Magic link request failed: user {email} is inactive")
            return False
            
        try:
            magic_link = self._generate_magic_link(email)
            self._send_magic_link_email(email, magic_link)
            return True
        except Exception as e:
            logger.error(f"Failed to send magic link email to {email}: {str(e)}", exc_info=True)
            return False
    
    def verify_magic_link(self, email: str, token: str) -> Optional[User]:
        """
        Verify a magic link token.
        Returns User if token is valid, None otherwise.
        """
        with self._get_db() as conn:
            row = conn.execute("""
                SELECT * FROM users 
                WHERE email = ? 
                AND magic_link_token = ?
                AND magic_link_expiry > ?
                AND is_active = 1
            """, (email.lower(), token, datetime.utcnow().isoformat())).fetchone()
            
            if row:
                # Clear the used token
                conn.execute("""
                    UPDATE users 
                    SET magic_link_token = NULL, 
                        magic_link_expiry = NULL,
                        last_login = ?
                    WHERE email = ?
                """, (datetime.utcnow().isoformat(), email.lower()))
                return User.from_db_row(row)
                
        return None