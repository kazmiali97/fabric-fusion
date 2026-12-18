"""
Send monthly usage statistics email to configured recipients.
Designed to be invoked by APScheduler on the first day of each month.
"""

import os
import smtplib
import logging
from datetime import datetime
from zoneinfo import ZoneInfo
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import List, Dict, Any, Tuple, Optional

from src.config_apply import CONFIG
from src.web.dashboard_storage import DashboardJobStorage
from pathlib import Path

# Initialize logger
logger = logging.getLogger(__name__)


def _parse_pkd_config(pkd_value: str) -> dict:
    """Parse a PKD (Packed) configuration string into a dictionary."""
    if not pkd_value:
        return {}
    
    try:
        # Split by | and filter out empty strings
        parts = [p for p in pkd_value.split("|") if p]
        return {k: v for k, v in (part.split("=") for part in parts)}
    except Exception:
        return {}


def _send_usage_stats_email(recipients: List[str], subject: str, html_body: str, text_body: str) -> bool:
    """
    Send usage stats email to recipients using SMTP.
    
    Args:
        recipients: List of email addresses to send to
        subject: Email subject line
        html_body: HTML email body
        text_body: Plain text email body
        
    Returns:
        True if email sent successfully, False otherwise
    """
    if not recipients:
        logger.warning("No recipients provided for usage stats email")
        return False
    
    msg = MIMEMultipart('alternative')
    msg['Subject'] = subject
    msg['From'] = CONFIG.EMAIL_FROM
    # Use comma-separated To field for all recipients
    msg['To'] = ', '.join(recipients)
    
    msg.attach(MIMEText(text_body, 'plain'))
    msg.attach(MIMEText(html_body, 'html'))
    
    last_error = None
    
    # Try primary SMTP (Postfix) first if enabled
    if getattr(CONFIG, 'USE_PRIMARY_SMTP', False):
        smtp_hosts = [CONFIG.SMTP_HOST]
        if CONFIG.SMTP_HOST == "host.docker.internal":
            smtp_hosts.extend(["172.17.0.1", "localhost"])  # Docker bridge IP and localhost fallback
        elif CONFIG.SMTP_HOST == "localhost":
            smtp_hosts.extend(["127.0.0.1"])  # Try IP address
        
        for host in smtp_hosts:
            try:
                logger.info(f"Attempting to connect to primary SMTP server at {host}:{CONFIG.SMTP_PORT}")
                with smtplib.SMTP(host, CONFIG.SMTP_PORT) as server:
                    server.send_message(msg)
                    logger.info(f"Usage stats email sent successfully to {recipients} via primary SMTP ({host})")
                    return True
            except Exception as e:
                last_error = e
                logger.warning(f"Failed to connect to primary SMTP {host}:{CONFIG.SMTP_PORT} - {str(e)}")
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
            backup_config = _parse_pkd_config(smtp_config_pkd)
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
                    server.send_message(msg, from_addr=email_address, to_addrs=recipients)
                    logger.info(f"Usage stats email sent successfully to {recipients} via backup SMTP ({smtp_server})")
                    return True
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
    logger.error(f"Failed to send usage stats email to {recipients} - both primary and backup SMTP failed")
    if last_error:
        logger.error(f"Last error: {str(last_error)}")
    return False


def _generate_email_body(monthly_data: List[Dict[str, Any]]) -> Tuple[str, str]:
    """
    Generate HTML and text email body from monthly data.
    
    Args:
        monthly_data: List of dicts with keys: year, month, count (in reverse chronological order)
        
    Returns:
        Tuple of (html_body, text_body)
    """
    # Get current time in Pacific Time
    pt_tz = ZoneInfo('America/Los_Angeles')
    now_pt = datetime.now(pt_tz)
    
    # Format timestamp
    timestamp_str = now_pt.strftime("%B %d, %Y at %I:%M %p PT")
    
    # Month name mapping
    month_names = [
        '', 'January', 'February', 'March', 'April', 'May', 'June',
        'July', 'August', 'September', 'October', 'November', 'December'
    ]
    
    # Generate table rows
    table_rows = []
    text_rows = []
    
    current_year = now_pt.year
    current_month = now_pt.month
    
    for data in monthly_data:
        year = data['year']
        month = data['month']
        count = data['count']
        
        month_name = month_names[month]
        formatted_count = f"{count:,}"  # USA format with commas
        
        # Check if this is the current month
        is_current = (year == current_year and month == current_month)
        
        if is_current:
            row_class = ' class="current-month"'
            month_display = f'{month_name} <em>(in progress)</em>'
        else:
            row_class = ''
            month_display = month_name
        
        table_rows.append(f"""
            <tr{row_class}>
                <td>{year}</td>
                <td>{month_display}</td>
                <td>{formatted_count}</td>
            </tr>
        """)
        
        # Text version
        progress_text = " (in progress)" if is_current else ""
        text_rows.append(f"{year}\t{month_name}{progress_text}\t{formatted_count}")
    
    table_body = ''.join(table_rows)
    text_body_lines = '\n'.join(text_rows)
    
    html_body = f"""<!DOCTYPE html>
<html>
<head>
    <style>
        body {{ font-family: Arial, sans-serif; line-height: 1.6; color: #333; }}
        h2 {{ color: #4a5568; }}
        table {{ border-collapse: collapse; width: 100%; max-width: 600px; margin: 20px 0; }}
        th, td {{ border: 1px solid #ddd; padding: 8px; text-align: left; }}
        th {{ background-color: #f2f2f2; font-weight: bold; }}
        .current-month {{ font-style: italic; color: #666; }}
        .report-time {{ color: #666; font-size: 0.9em; margin-bottom: 20px; }}
    </style>
</head>
<body>
    <h2>Image Generation Usage Statistics</h2>
    <p class="report-time">Report generated: {timestamp_str}</p>
    
    <table>
        <thead>
            <tr>
                <th>Year</th>
                <th>Month</th>
                <th>Images Generated</th>
            </tr>
        </thead>
        <tbody>
            {table_body}
        </tbody>
    </table>
    
    <p style="margin-top: 20px; font-size: 0.9em; color: #666;">
        <em>Note: Current month statistics are incomplete and reflect data up to the report generation time.</em>
    </p>
</body>
</html>"""
    
    text_body = f"""Image Generation Usage Statistics

Report generated: {timestamp_str}

Year\tMonth\tImages Generated
{text_body_lines}

Note: Current month statistics are incomplete and reflect data up to the report generation time."""
    
    return html_body, text_body


def send_usage_stats_email(recipients: Optional[List[str]] = None) -> bool:
    """
    Main function to send monthly usage statistics email.

    When called by the scheduler (recipients=None), an idempotency guard prevents
    duplicate sends for the same month, and the just-completed month's count is
    snapshotted into monthly_usage_snapshots before the email is built so the data
    survives the 30-day dashboard_jobs pruning window.

    When called manually (recipients provided), the guard is skipped so staff can
    always trigger a test send.

    Args:
        recipients: Optional list of email addresses. None → uses CONFIG.USAGE_STATS_EMAIL_RECIPIENTS.

    Returns:
        True on success (including when no recipients configured), False on failure.
    """
    try:
        is_scheduled_run = recipients is None
        if is_scheduled_run:
            recipients = getattr(CONFIG, 'USAGE_STATS_EMAIL_RECIPIENTS', [])

        if not recipients or (isinstance(recipients, list) and len(recipients) == 0):
            logger.warning("No recipients configured for usage stats email. Monthly email not sent.")
            return True

        db_path = str(Path(CONFIG["LOG_DIR"]) / 'dashboard_jobs.sqlite')
        storage = DashboardJobStorage(db_path=db_path)

        # Determine the just-completed month using PT (matches the 1st-of-month cron schedule)
        pt_tz = ZoneInfo('America/Los_Angeles')
        now_pt = datetime.now(pt_tz)
        prev_month = now_pt.month - 1 or 12
        prev_year = now_pt.year if now_pt.month > 1 else now_pt.year - 1

        # Idempotency guard: skip duplicate scheduled sends for the same month
        if is_scheduled_run and storage.was_monthly_email_sent(prev_year, prev_month):
            logger.info(f"Monthly usage email for {prev_year}-{prev_month:02d} already sent; skipping duplicate.")
            return True

        # Snapshot the just-completed month so it survives future pruning
        logger.info(f"Snapshotting usage count for {prev_year}-{prev_month:02d}...")
        storage.snapshot_and_record_month(prev_year, prev_month)

        # Build monthly data using persistent snapshots for history, live for current month
        logger.info("Querying monthly image counts...")
        monthly_data = storage.get_monthly_counts_for_email(months=14)
        monthly_data.reverse()  # Most recent first for the email

        logger.info("Generating email body...")
        html_body, text_body = _generate_email_body(monthly_data)

        subject = "Usage Stats for AcmeApparel Fabric Fusion"
        logger.info(f"Sending usage stats email to {len(recipients)} recipient(s)...")
        success = _send_usage_stats_email(recipients, subject, html_body, text_body)

        if success:
            if is_scheduled_run:
                storage.record_monthly_email_sent(prev_year, prev_month)
            logger.info("Usage stats email sent successfully")
        else:
            logger.error("Failed to send usage stats email")

        return success

    except Exception as e:
        logger.error(f"Error sending usage stats email: {str(e)}", exc_info=True)
        return False
