"""Email bot for sending and processing Goodman's Scheduler emails.

This module provides the EmailBot class, which:
- Sends outbound email via SMTP (always tries primary first, then backup on failure).
- Watches a local directory for outgoing messages and sends them.
- Can run a loop that processes queued emails (e.g. magic links, notifications).

Configuration comes from CONFIG (config_apply); SMTP settings are read from
CONFIG.SMTP_CONFIG_PKD. Do not import this file directly for config—use config_apply.
"""
from email.mime.text import MIMEText
import smtplib
import ssl
import argparse
import logging
import os
import asyncio
import glob
import time
from typing import List, Optional
from email import message_from_bytes
from totodev.local_file_cache import LocalFileCache
from src.config_apply import CONFIG

# Optional: Mailgun HTTP API fallback when SMTP is blocked/failing
try:
    import requests
except ImportError:
    requests = None


class EmailBot:
    def __init__(self, email_address: str = None, file_cache: LocalFileCache = None):
        self._setup_smtp_config()
        self._ensure_magic_link_dir()

    def _setup_smtp_config(self):
        """Setup SMTP configuration from CONFIG."""
        self.smtp_server_info = CONFIG.SMTP_CONFIG_PKD
        # CONFIG automatically parses _PKD values into dicts, so check if it's already a dict
        if isinstance(self.smtp_server_info, dict):
            self.smtp_server = self.smtp_server_info
        else:
            # If it's still a string, parse it manually
            self.smtp_server = self.parse_pkd_config(self.smtp_server_info)
        self._extract_smtp_settings()

    def _extract_smtp_settings(self):
        """Extract SMTP settings from parsed config."""
        self.smtp_port = self.smtp_server.get("smtp_port")
        self.smtp_host = self.smtp_server.get("smtp_host")
        self.smtp_username = self.smtp_server.get("smtp_username")
        self.smtp_password = self.smtp_server.get("smtp_password")
        self.smtp_from_email = CONFIG.EMAIL_BOT_ADDRESS
        self.smtp_to_email = self.smtp_server.get("smtp_to_email")

    def _ensure_magic_link_dir(self):
        """Ensure magic link directory exists."""
        current_dir = os.path.dirname(os.path.abspath(__file__))
        magic_link_dir = os.path.join(current_dir, "emails_to_send")
        os.makedirs(magic_link_dir, exist_ok=True)

    def parse_pkd_config(self, pkd_value: str) -> dict:
        """Parse a PKD (Packed) configuration string into a dictionary."""
        if not pkd_value:
            return {}
        try:
            parts = [p for p in pkd_value.split("|") if p]
            return dict(part.split("=") for part in parts)
        except Exception:
            return {}

    def send_smtp(self, subject: str, body: str, recipients: List[str]) -> None:
        """Sends an email via primary SMTP first, then backup SMTP on failure."""
        msg = self._create_message(subject, body, recipients)
        # Always try primary SMTP first across environments, then backup.
        last_error = self._try_primary_smtp(msg, recipients)
        if last_error:
            last_error = self._try_backup_smtp(msg, recipients, last_error)
        if last_error:
            raise last_error

    def _create_message(self, subject: str, body: str, recipients: List[str]) -> MIMEText:
        """Create MIME message for email."""
        msg = MIMEText(body, 'html')
        msg['Subject'] = subject
        msg['From'] = self.smtp_from_email
        msg['To'] = ", ".join(recipients)
        return msg

    def _try_primary_smtp(self, msg: MIMEText, recipients: List[str]) -> Optional[Exception]:
        """Try sending via primary SMTP in all environments."""
        smtp_hosts = [
            getattr(CONFIG, "SMTP_HOST", None),
            self.smtp_host,
            "host.docker.internal",
            "172.17.0.1",
        ]
        # Preserve order while removing empty/duplicate hosts.
        smtp_hosts = [host for i, host in enumerate(smtp_hosts) if host and host not in smtp_hosts[:i]]
        if not smtp_hosts:
            return Exception("Primary SMTP not configured")
        for host in smtp_hosts:
            if not host:
                continue
            if self._try_send_primary(host, msg, recipients):
                return None
        return Exception("Primary SMTP failed")

    def _try_send_primary(self, host: str, msg: MIMEText, recipients: List[str]) -> bool:
        """Try sending via a single primary SMTP host."""
        try:
            logging.info(f"Attempting to connect to primary SMTP server at {host}:{CONFIG.SMTP_PORT}")
            with smtplib.SMTP(host, CONFIG.SMTP_PORT) as smtp:
                smtp.send_message(msg)
                logging.info(f"Email sent successfully to {recipients} via primary SMTP ({host})")
                return True
        except Exception as e:
            logging.warning(f"Failed to connect to primary SMTP {host}:{CONFIG.SMTP_PORT} - {str(e)}")
            return False

    def _try_backup_smtp(self, msg: MIMEText, recipients: List[str], last_error: Exception) -> Optional[Exception]:
        """Try sending via backup SMTP server (587 STARTTLS preferred for Mailgun)."""
        logging.info("Attempting backup SMTP...")
        try:
            backup_config = self._get_backup_config()
            if backup_config:
                self._send_via_backup(msg, recipients, backup_config)
                return None
            logging.error("SMTP_CONFIG_PKD not found or missing required fields in CONFIG")
        except Exception as e:
            logging.error(f"Backup SMTP also failed: {str(e)}")
        logging.error(f"Failed to send email to {recipients} - both primary and backup SMTP failed")
        return last_error

    def _get_backup_config(self) -> Optional[dict]:
        """Get backup SMTP configuration from CONFIG. Accepts smtp_server or smtp_host, password or smtp_password."""
        smtp_config_pkd = CONFIG.SMTP_CONFIG_PKD
        if not smtp_config_pkd:
            return None
        if isinstance(smtp_config_pkd, dict):
            backup_config = smtp_config_pkd
        else:
            backup_config = self.parse_pkd_config(smtp_config_pkd)
        server = backup_config.get("smtp_server") or backup_config.get("smtp_host")
        password = backup_config.get("password") or backup_config.get("smtp_password")
        if server and password:
            return backup_config
        logging.error(f"Backup SMTP_CONFIG_PKD missing required fields (smtp_server/smtp_host, password/smtp_password). Available keys: {list(backup_config.keys()) if backup_config else 'None'}")
        return None

    def _send_via_backup(self, msg: MIMEText, recipients: List[str], backup_config: dict) -> None:
        """Send email via backup SMTP server; fall back to Mailgun HTTP API if SMTP fails and api_key/domain are set."""
        config = self._extract_backup_config(backup_config)
        self._set_backup_message_headers(msg, config["email_address"])
        try:
            self._send_backup_smtp(msg, recipients, config)
        except Exception as smtp_err:
            if self._send_via_mailgun_http(msg, recipients, backup_config):
                return
            raise smtp_err

    def _extract_backup_config(self, backup_config: dict) -> dict:
        """Extract configuration values from backup config (normalize key names)."""
        server = backup_config.get("smtp_server") or backup_config.get("smtp_host")
        email = (
            backup_config.get("email_address")
            or backup_config.get("smtp_username")
            or backup_config.get("smtp_from_email")
        )
        password = backup_config.get("password") or backup_config.get("smtp_password")
        return {
            "smtp_server": server,
            "smtp_port": int(backup_config.get("smtp_port") or backup_config.get("smtp_port_number") or "587"),
            "email_address": email,
            "password": password,
        }

    def _set_backup_message_headers(self, msg: MIMEText, email_address: str):
        """Set From and Sender headers for backup SMTP."""
        msg['From'] = email_address
        msg['Sender'] = "Goodmans Login Link"

    def _send_via_mailgun_http(self, msg: MIMEText, recipients: List[str], backup_config: dict) -> bool:
        """Send via Mailgun HTTP API when SMTP fails. Requires api_key and domain in backup config. Returns True if sent."""
        if not requests:
            return False
        api_key = backup_config.get("api_key") or backup_config.get("mailgun_api_key")
        domain = backup_config.get("domain") or backup_config.get("mailgun_domain")
        if not api_key or not domain:
            logging.debug("Mailgun HTTP fallback skipped: api_key and domain not in SMTP_CONFIG_PKD")
            return False
        from_addr = backup_config.get("email_address") or backup_config.get("smtp_username") or backup_config.get("smtp_from_email")
        if not from_addr:
            return False
        try:
            region = (backup_config.get("mailgun_region") or "us").lower()
            base = "https://api.eu.mailgun.net" if region == "eu" else "https://api.mailgun.net"
            url = f"{base}/v3/{domain}/messages"
            subject = msg.get("Subject", "")
            body = msg.get_payload(decode=True)
            if isinstance(body, bytes):
                body = body.decode("utf-8", errors="replace")
            data = {"from": from_addr, "to": ",".join(recipients), "subject": subject, "html": body}
            logging.info("Sending via Mailgun HTTP API (SMTP fallback)")
            r = requests.post(url, auth=("api", api_key), data=data, timeout=30)
            r.raise_for_status()
            logging.info(f"Email sent successfully to {recipients} via Mailgun HTTP API")
            return True
        except Exception as e:
            logging.warning(f"Mailgun HTTP API send failed: {e}")
            return False

    def _try_smtp_to_host(self, server: str, msg: MIMEText, recipients: List[str], email_addr: str, password: str) -> Optional[Exception]:
        """Try sending to one SMTP host on 587, 2525, 465. Returns None on success, last exception on failure."""
        tls_context = ssl.create_default_context()
        last_error = None
        for try_port in (587, 2525):
            try:
                logging.info(f"Attempting backup SMTP at {server}:{try_port} (STARTTLS)")
                with smtplib.SMTP(server, try_port) as smtp:
                    smtp.starttls(context=tls_context)
                    smtp.login(email_addr, password)
                    smtp.send_message(msg, from_addr=email_addr, to_addrs=recipients)
                logging.info(f"Email sent successfully to {recipients} via backup SMTP ({server}:{try_port})")
                return None
            except Exception as e:
                last_error = e
                logging.warning(f"Backup SMTP {server}:{try_port} STARTTLS failed: {e}")
        try:
            logging.info(f"Attempting backup SMTP at {server}:465 (SSL)")
            with smtplib.SMTP_SSL(server, 465, context=tls_context) as smtp:
                smtp.login(email_addr, password)
                smtp.send_message(msg, from_addr=email_addr, to_addrs=recipients)
            logging.info(f"Email sent successfully to {recipients} via backup SMTP ({server}:465)")
            return None
        except Exception as e:
            last_error = e
            logging.warning(f"Backup SMTP {server}:465 SSL failed: {e}")
        return last_error

    def _send_backup_smtp(self, msg: MIMEText, recipients: List[str], config: dict):
        """Send via backup SMTP. Tries configured server, then Mailgun EU if US failed (smtp.eu.mailgun.org)."""
        server = config["smtp_server"]
        email_addr = config["email_address"]
        password = config["password"]
        if not email_addr:
            raise ValueError("Backup SMTP missing email_address / smtp_username / smtp_from_email")

        err = self._try_smtp_to_host(server, msg, recipients, email_addr, password)
        if err is None:
            return
        # If US Mailgun failed, try EU endpoint (many accounts are EU; US server closes connection otherwise)
        if server and "smtp.mailgun.org" in server and "eu.mailgun" not in server:
            logging.info("Trying Mailgun EU SMTP (smtp.eu.mailgun.org) after US endpoint failed")
            err_eu = self._try_smtp_to_host("smtp.eu.mailgun.org", msg, recipients, email_addr, password)
            if err_eu is None:
                return
        if err:
            raise err

    def parse_eml_file(self, file_path: str) -> dict:
        """Parse .eml file and extract subject, body, recipients."""
        with open(file_path, "rb") as f:
            message = message_from_bytes(f.read())
        subject = message['Subject']
        recipients = self._extract_recipients(message)
        body = self._extract_body(message)
        return {'subject': subject, 'body': body, 'recipients': recipients}

    def _extract_recipients(self, message) -> List[str]:
        """Extract recipients from message."""
        to = message['To']
        return to.split(",") if to else []

    def _extract_body(self, message) -> str:
        """Extract body from message."""
        if message.is_multipart():
            return self._extract_multipart_body(message)
        return message.get_payload(decode=True).decode(message.get_content_charset())

    def _extract_multipart_body(self, message) -> str:
        """Extract body from multipart message."""
        for part in message.walk():
            if part.get_content_type() == "text/html":
                return part.get_payload(decode=True).decode(part.get_content_charset())
        return ""

    def check_email_dir_and_send_smtp(self):
        """Check emails_to_send folder for .eml files and send them via SMTP."""
        eml_folder_path = self._get_eml_folder_path()
        if not os.path.exists(eml_folder_path):
            return
        eml_files = glob.glob(eml_folder_path + "/*.eml")
        for file in eml_files:
            self._process_eml_file(file)

    def _get_eml_folder_path(self) -> str:
        """Get path to emails_to_send folder."""
        current_dir = os.path.dirname(os.path.abspath(__file__))
        return os.path.join(current_dir, "emails_to_send")

    def _process_eml_file(self, file_path: str):
        """Process a single .eml file and send it."""
        try:
            parsed = self.parse_eml_file(file_path)
            self.send_smtp(parsed['subject'], parsed['body'], parsed['recipients'])
            os.remove(file_path)
            time.sleep(1)
        except Exception as e:
            logging.error(f"Failed to send magic link email: {e}")

def setup_logging(logfile=None):
    """Sets up the logging for the system"""
    log_level = logging.INFO
    logging.basicConfig(
        filename=logfile,
        level=log_level,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )

async def run_email_bot_loop(args):
    """Run the main email bot loop, checking email folders in each iteration."""
    if args.logfile:
        setup_logging(args.logfile)
    email_bot = _create_email_bot()
    int_wait_time = int(CONFIG['CHECK_FREQUENCY_SECONDS'])
    error_count = 0
    last_error = None
    while True:
        try:
            email_bot.check_email_dir_and_send_smtp()
        except Exception as e:
            error_count += 1
            last_error = str(e)
            if error_count == 1:
                logging.error(f"Error in monitoring loop: {e}", exc_info=True)
            elif error_count % 100 == 0:
                logging.error(f"Repeated error in monitoring loop ({error_count} occurrences): {last_error}")
        await asyncio.sleep(int_wait_time)

def _create_email_bot() -> EmailBot:
    """Create and return EmailBot instance."""
    work_dir = os.path.dirname(os.path.abspath(__file__))
    file_cache = LocalFileCache(os.path.join(work_dir, "email_cache"), default_retention_days=1)
    return EmailBot(CONFIG['EMAIL_BOT_ADDRESS'], file_cache)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Email Bot Daemon that monitors a specified mailbox.")
    parser.add_argument("--logfile", help="Specify the location of a logfile.")
    args = parser.parse_args()
    setup_logging(logfile=args.logfile)
    asyncio.run(run_email_bot_loop(args))