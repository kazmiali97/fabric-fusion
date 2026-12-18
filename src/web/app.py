"""
Web application for fabric fusion functionality.
Based on REQ_UI_PROTO.html design using CLI service for image generation.
"""

import os
import json
import uuid
import asyncio
import csv
import hmac
import io
import logging
import signal
import sys
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from pathlib import Path
from werkzeug.utils import secure_filename
from flask import Flask, request, jsonify, render_template, session, redirect, url_for, flash, Response, send_from_directory, send_file

from src.config_apply import CONFIG
from src.core.database import SwatchLogger
from .cli_service import CLIService
from .batch_manager import BatchManager
from .user_manager import UserManager


def setup_logging():
    """Set up comprehensive logging for the web application."""
    # Create logs directory if it doesn't exist
    log_dir = Path(CONFIG["LOG_DIR"])
    log_dir.mkdir(parents=True, exist_ok=True)
    
    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler(log_dir / 'web_app.log'),
            logging.StreamHandler()  # Also log to console
        ]
    )
    
    # Set specific loggers to INFO level
    logging.getLogger('src.web').setLevel(logging.INFO)
    logging.getLogger('src.core').setLevel(logging.INFO)
    logging.getLogger('werkzeug').setLevel(logging.INFO)


def parse_log_text(log_text: str) -> list:
    """Parse log text output into structured transaction records."""
    transactions = []
    if not log_text.strip():
        return transactions
    
    # Split by separator lines
    entries = log_text.split('-' * 50)
    
    for entry in entries:
        entry = entry.strip()
        if not entry or entry.startswith('Found') or len(entry) < 10:
            continue
        
        # Parse each log entry
        lines = [line.strip() for line in entry.split('\n') if line.strip()]
        if len(lines) < 4:  # Minimum: Batch, Model, Swatch, Success
            continue
        
        transaction = {}
        for line in lines:
            if line.startswith('Batch:'):
                transaction['batch_id'] = line.replace('Batch:', '').strip()
            elif line.startswith('Model:'):
                transaction['model_image'] = line.replace('Model:', '').strip()
            elif line.startswith('Swatch:'):
                transaction['swatch_image'] = line.replace('Swatch:', '').strip()
            elif line.startswith('Output:'):
                transaction['output_file'] = line.replace('Output:', '').strip()
            elif line.startswith('Success:'):
                transaction['succeeded'] = line.replace('Success:', '').strip().lower() == 'yes'
            elif line.startswith('Error:'):
                transaction['error_message'] = line.replace('Error:', '').strip()
            elif line.startswith('Date:'):
                transaction['exec_datetime'] = line.replace('Date:', '').strip()
        
        if transaction.get('batch_id'):
            transactions.append(transaction)
    
    return transactions

# Set up logging
setup_logging()
web_logger = logging.getLogger(__name__)

# Log configuration on startup
web_logger.info(f"Starting server with allowed extensions: {CONFIG.ALLOWED_EXTENSIONS}")

# Get configuration

def signal_handler(signum, frame):
    """Handle shutdown signals gracefully."""
    web_logger.info(f"Received signal {signum}, shutting down gracefully...")
    if 'purging_service' in globals():
        purging_service.stop()
    if 'queue_manager' in globals() and queue_manager:
        queue_manager.stop()
    if 'scheduler' in globals() and scheduler:
        scheduler.shutdown()
    sys.exit(0)

# Register signal handlers
signal.signal(signal.SIGINT, signal_handler)
signal.signal(signal.SIGTERM, signal_handler)

app = Flask(__name__)
app.secret_key = CONFIG.FLASK_SECRET_KEY
# Convert relative paths to absolute paths for Flask
app.config['UPLOAD_FOLDER'] = str(Path(CONFIG["UPLOAD_FOLDER"]).resolve())
app.config['OUTPUT_FOLDER'] = str(Path(CONFIG["OUTPUT_FOLDER"]).resolve())
# Set maximum file size from config
app.config['MAX_CONTENT_LENGTH'] = CONFIG.MAX_FILE_SIZE_BYTES

# Custom Jinja2 filters
@app.template_filter('to_mst')
def to_mst(dt):
    """Convert datetime to Mountain Standard Time."""
    if dt is None:
        return None
    if isinstance(dt, str):
        dt = datetime.fromisoformat(dt)
    # Convert to MST (UTC-7)
    mst = dt.astimezone(ZoneInfo('America/Denver'))
    return mst.strftime('%Y-%m-%d %H:%M MST')

# Ensure required directories exist
CONFIG.ensure_directories()

# Initialize services
logger = SwatchLogger(db_path=str(Path(CONFIG["LOG_DIR"]) / 'fabric_fusion_server_logs.sqlite'))
cli_service = CLIService()

# Import and initialize dashboard storage and permanent batch job history (never pruned)
from .dashboard_storage import DashboardJobStorage
from .batch_job_history_storage import BatchJobHistoryStorage
batch_job_history_storage = BatchJobHistoryStorage()
dashboard_storage = DashboardJobStorage(
    db_path=str(Path(CONFIG["LOG_DIR"]) / 'dashboard_jobs.sqlite'),
    history_storage=batch_job_history_storage,
)

# Import and initialize purging service
from src.core.purging_service import PurgingService
purging_service = PurgingService()

# Import and initialize queue manager if queue mode is enabled
queue_manager = None
if getattr(CONFIG, 'ENABLE_QUEUE_MODE', True):
    from .queue_manager import QueueManager
    queue_manager = QueueManager(dashboard_storage=dashboard_storage, config=CONFIG)

batch_manager = BatchManager(logger, cli_service, dashboard_storage, queue_manager)
user_manager = UserManager()

# Import and initialize tags manager
from .tags_manager import TagsManager
tags_manager = TagsManager()

# Import and initialize instructions manager
from .instructions_manager import InstructionsManager
instructions_manager = InstructionsManager()

# Import and initialize models manager
from .models_manager import ModelsManager
models_manager = ModelsManager()

# Import and initialize swatch CAD manager
from .swatch_cad_manager import SwatchCADManager
swatch_cad_manager = SwatchCADManager()

# Start queue manager if enabled
if queue_manager:
    queue_manager.batch_manager = batch_manager  # Set the batch_manager reference
    queue_manager.start()
    web_logger.info("Queue manager started")

# Start purging service
if CONFIG.ENABLE_PURGING_SERVICE:
    purging_service.start()
    web_logger.info("Purging service started")

# Initialize and start APScheduler for scheduled tasks
try:
    from apscheduler.schedulers.background import BackgroundScheduler
    from apscheduler.triggers.cron import CronTrigger
    from pytz import timezone as pytz_timezone
    
    scheduler = BackgroundScheduler(timezone=pytz_timezone('America/Los_Angeles'))
    
    # Register monthly usage stats task
    from src.utils.send_monthly_usage_stats import send_usage_stats_email
    scheduler.add_job(
        send_usage_stats_email,
        trigger=CronTrigger(day=1, hour=6, minute=0, timezone='America/Los_Angeles'),
        id='monthly_usage_stats',
        replace_existing=True
    )
    
    scheduler.start()
    web_logger.info("APScheduler started - monthly usage stats email scheduled for 1st of each month at 6:00 AM PT")
except Exception as e:
    web_logger.error(f"Failed to initialize APScheduler: {str(e)}", exc_info=True)
    scheduler = None

# First-time monthly_usage_snapshots seed: fire the usage email once in the background
if getattr(dashboard_storage, '_needs_first_email', False):
    try:
        import threading
        from src.utils.send_monthly_usage_stats import send_usage_stats_email as _send_initial_email
        threading.Thread(target=_send_initial_email, daemon=True, name='initial_usage_email').start()
        web_logger.info("First-time monthly_usage_snapshots table detected — queuing initial usage stats email")
    except Exception as e:
        web_logger.error(f"Failed to queue initial usage stats email: {str(e)}", exc_info=True)

# Auto-migration for swatch_combo_id (runs in background on startup)
def check_and_migrate_swatch_combo_ids():
    """Check if migration is needed and run it in background if required."""
    try:
        # Quick check: are there any batches with matrix_combinations that need migration?
        all_jobs = dashboard_storage.get_all_jobs()
        matrix_batches = [job for job in all_jobs if job.get('matrix_combinations')]
        
        if not matrix_batches:
            return  # No matrix batches, no migration needed
        
        # Check if any images are missing swatch_combo_id OR have duplicate IDs
        needs_migration = False
        for job in matrix_batches:
            generated_images = job.get('generated_images', [])
            if generated_images:
                # Check for missing swatch_combo_id
                for img in generated_images:
                    if not img.get('swatch_combo_id'):
                        needs_migration = True
                        break
                
                # Check for duplicate IDs (images with same ID but different URLs)
                if not needs_migration:
                    seen_ids = {}
                    for img in generated_images:
                        img_id = img.get('id', '')
                        if img_id in seen_ids:
                            # Duplicate ID found
                            if seen_ids[img_id].get('url') != img.get('url'):
                                needs_migration = True
                                break
                        else:
                            seen_ids[img_id] = img
                
                if needs_migration:
                    break
        
        if not needs_migration:
            web_logger.info("Swatch combo ID migration: No batches require migration")
            return
        
        web_logger.info(f"Swatch combo ID migration: Found batches requiring migration, starting background migration...")
        
        # Run migration in background thread
        import threading
        def run_migration():
            try:
                updated_count = 0
                total_images_updated = 0
                
                for job in matrix_batches:
                    batch_id = job['id']
                    matrix_combinations = job.get('matrix_combinations', [])
                    generated_images = job.get('generated_images', [])
                    
                    if not generated_images or not matrix_combinations:
                        continue
                    
                    needs_update = False
                    updated_images = []
                    seen_ids = {}  # Track IDs to detect and fix duplicates
                    
                    for img in generated_images:
                        img = img.copy()  # Work with a copy to avoid modifying original
                        
                        # Check if image needs swatch_combo_id
                        if not img.get('swatch_combo_id'):
                            needs_update = True
                            
                            # Try to find the combo using combination_info
                            combo_id = None
                            combination_info = img.get('combination_info', {})
                            
                            if combination_info:
                                # Method 1: Use swatch_combo_id from combination_info if present
                                combo_id = combination_info.get('swatch_combo_id')
                                
                                # Method 2: Match by swatch_name
                                if not combo_id:
                                    swatch_name = combination_info.get('swatch_name')
                                    if swatch_name:
                                        for combo in matrix_combinations:
                                            if combo.get('swatch_combo', {}).get('name') == swatch_name:
                                                combo_id = combo.get('swatch_combo', {}).get('id')
                                                break
                                
                                # Method 3: Match by combination_index
                                if not combo_id:
                                    combination_index = combination_info.get('combination_index')
                                    if combination_index and combination_index > 0:
                                        # combination_index is 1-based, convert to 0-based
                                        combo_idx = combination_index - 1
                                        if combo_idx < len(matrix_combinations):
                                            combo_id = matrix_combinations[combo_idx].get('swatch_combo', {}).get('id')
                            
                            # If we found a combo_id, add it to the image
                            if combo_id:
                                img['swatch_combo_id'] = combo_id
                                # Also ensure combination_info has it
                                if 'combination_info' not in img:
                                    img['combination_info'] = {}
                                img['combination_info']['swatch_combo_id'] = combo_id
                        
                        # Fix duplicate IDs by including combination_index
                        combination_info = img.get('combination_info', {})
                        combination_index = combination_info.get('combination_index')
                        current_id = img.get('id', '')
                        
                        # Check if ID needs fixing (doesn't include combination_index)
                        if combination_index and not current_id.startswith(f"img_{batch_id}_combo"):
                            needs_update = True
                            # Extract the index part from current ID (e.g., "img_batch_0" -> "0")
                            if '_' in current_id:
                                parts = current_id.split('_')
                                if len(parts) >= 3:
                                    img_index = parts[-1]
                                    new_id = f"img_{batch_id}_combo{combination_index}_img{img_index}"
                                    
                                    # Check if this new ID already exists
                                    if new_id in seen_ids:
                                        # Add timestamp to make it unique
                                        import time
                                        new_id = f"img_{batch_id}_combo{combination_index}_img{img_index}_{int(time.time() * 1000)}"
                                    
                                    old_id = current_id
                                    img['id'] = new_id
                                    web_logger.info(f"  Fixed duplicate ID: {old_id} -> {new_id}")
                        
                        # Track IDs to detect duplicates
                        if img['id'] in seen_ids:
                            web_logger.warning(f"  Duplicate ID still exists: {img['id']} (URLs: {seen_ids[img['id']].get('url')} vs {img.get('url')})")
                        else:
                            seen_ids[img['id']] = img
                        
                        updated_images.append(img)
                    
                    # Update the batch if we made changes
                    if needs_update:
                        try:
                            dashboard_storage.update_job(batch_id, generated_images=updated_images)
                            updated_count += 1
                            total_images_updated += len([img for img in updated_images if img.get('swatch_combo_id')])
                        except Exception as e:
                            web_logger.error(f"Migration: Failed to update batch {batch_id}: {e}")
                
                if updated_count > 0:
                    web_logger.info(f"Swatch combo ID migration complete: {updated_count} batches updated, {total_images_updated} images updated")
                else:
                    web_logger.info("Swatch combo ID migration: No batches required updates")
            except Exception as e:
                web_logger.error(f"Swatch combo ID migration error: {e}", exc_info=True)
        
        # Start migration in background thread
        migration_thread = threading.Thread(target=run_migration, daemon=True)
        migration_thread.start()
        
    except Exception as e:
        web_logger.warning(f"Swatch combo ID migration check failed: {e}", exc_info=True)

# Run migration check on startup (non-blocking)
check_and_migrate_swatch_combo_ids()

# Static file versioning based on file modification time
def get_static_version(filename):
    """Get version based on file modification time for cache busting."""
    try:
        static_path = Path(app.static_folder) / filename
        if static_path.exists():
            # Use modification time as version (Unix timestamp)
            mtime = static_path.stat().st_mtime
            return str(int(mtime))
    except Exception as e:
        web_logger.warning(f"Error getting static file version for {filename}: {e}")
    # Fallback to current timestamp if file doesn't exist
    return str(int(datetime.now().timestamp()))

@app.template_global()
def static_versioned(filename):
    """Generate versioned static file URL with cache-busting query parameter."""
    version = get_static_version(filename)
    base_url = url_for('static', filename=filename)
    return f"{base_url}?v={version}"

# Make config available to templates
@app.context_processor
def inject_config():
    return {'config': CONFIG, 'static_versioned': static_versioned}

def allowed_file(filename):
    if '.' not in filename:
        web_logger.warning(f"File {filename} has no extension")
        return False
    ext = filename.rsplit('.', 1)[1].lower()
    is_allowed = ext in CONFIG.ALLOWED_EXTENSIONS
    web_logger.info(f"File extension check: {filename} -> {ext} -> allowed: {is_allowed}")
    web_logger.info(f"Current allowed extensions: {CONFIG.ALLOWED_EXTENSIONS}")
    return is_allowed

# Authentication helpers
def login_required(f):
    from functools import wraps
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_email' not in session:
            flash('Please log in to access this page.', 'error')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

# Error handlers
@app.errorhandler(Exception)
def handle_exception(e):
    """Handle all unhandled exceptions with detailed logging."""
    web_logger.error(f"Unhandled exception: {str(e)}", exc_info=True)
    return jsonify({'error': 'Internal server error'}), 500

@app.errorhandler(500)
def internal_error(e):
    """Handle 500 errors with logging."""
    web_logger.error(f"500 error: {str(e)}", exc_info=True)
    return jsonify({'error': 'Internal server error'}), 500

# Routes
@app.route('/')
def index():
    """Redirect to dashboard."""
    return redirect(url_for('dashboard'))

from werkzeug.exceptions import RequestEntityTooLarge

@app.errorhandler(RequestEntityTooLarge)
def handle_file_too_large(e):
    """Handle file size exceeded error."""
    web_logger.warning(f"File upload failed: File too large. Max size: {app.config.get('MAX_CONTENT_LENGTH', 'unknown')} bytes")
    # Check if this is an API request
    if request.path.startswith('/api/'):
        return jsonify({
            'success': False,
            'error': f'File too large. Maximum file size is {app.config.get("MAX_CONTENT_LENGTH", 16*1024*1024) / (1024*1024):.0f}MB.'
        }), 413
    else:
        flash('File too large. Maximum file size is 16MB.', 'error')
        return redirect(request.referrer or url_for('dashboard'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    """Handle user login with magic link."""
    try:
        if request.method == 'POST':
            email = request.form.get('email')
            if not email:
                raise ValueError("Email is required")
                
            resend = request.form.get('resend') == 'true'
            

            # Check if user exists
            user = user_manager.get_user(email)
            if not user:
                web_logger.warning(f"Login attempt for non-existent user: {email}")
                flash('No account found with this email address.', 'error')
                return render_template('login.html', magic_link_sent=False)
                
            # Send or resend magic link
            if user_manager.request_magic_link(email):
                web_logger.info(f"Magic link sent to {email}")
                return render_template('login.html', magic_link_sent=True, email=email)
            else:
                web_logger.warning(f"Failed to send magic link to {email}")
                flash('Unable to send login link. Please try again.', 'error')
        
        return render_template('login.html', magic_link_sent=False)
        
    except Exception as e:
        web_logger.error(f"Login error: {str(e)}", exc_info=True)
        flash(f'Login error: {str(e)}', 'error')
        return render_template('login.html', magic_link_sent=False)

@app.route('/login/verify')
def verify_login():
    """Verify magic link and log user in."""
    email = request.args.get('email')
    token = request.args.get('token')
    
    if not email or not token:
        flash('Invalid login link.', 'error')
        return redirect(url_for('login'))
    
    user = user_manager.verify_magic_link(email, token)
    if user:
        session['user_email'] = email
        session['user_role'] = 'admin' if user.is_admin else 'user'
        web_logger.info(f"User {email} logged in via magic link")
        flash('Login successful!', 'success')
        return redirect(url_for('dashboard'))
    else:
        web_logger.warning(f"Invalid or expired magic link for {email}")
        flash('Invalid or expired login link. Please request a new one.', 'error')
        return redirect(url_for('login'))

@app.route('/logout')
def logout():
    """Handle user logout."""
    if 'user_email' in session:
        web_logger.info(f"User {session['user_email']} logged out")
        session.clear()
    flash('You have been logged out.', 'info')
    return redirect(url_for('login'))

@app.route('/bypass-wp', methods=['GET', 'POST'])
def bypass_wp():
    """Bypass login with a configured code - signs in user as Demo-Bypass.

    The expected code is sourced from CONFIG['BYPASS_WP_CODE'] (env-driven, declared
    in EXPECTED_KEYS for deployed configs). If the configured code is empty, the
    bypass is disabled and every attempt is rejected.
    """
    bypass_code = CONFIG['BYPASS_WP_CODE']
    try:
        if request.method == 'POST':
            code = request.form.get('code', '').strip()

            # Reject when the bypass is disabled (empty code) or the code doesn't match.
            # hmac.compare_digest avoids leaking the code length/prefix via timing.
            if not bypass_code or not hmac.compare_digest(code, bypass_code):
                web_logger.warning("Invalid bypass code attempted")
                flash('Invalid code. Please try again.', 'error')
                return render_template('bypass_wp.html')

            # Code is correct, sign in as Demo-Bypass
            email = 'Demo-Bypass'
            
            # Check if user exists, create if not
            user = user_manager.get_user(email)
            if not user:
                web_logger.info(f"Creating user {email} via bypass")
                try:
                    user = user_manager.create_user(email, is_admin=False, is_active=True)
                except ValueError:
                    # User might have been created between check and create
                    user = user_manager.get_user(email)
                    if not user:
                        raise
            
            # Update last login
            user_manager.update_last_login(email)
            
            # Set session
            session['user_email'] = email
            session['user_role'] = 'admin' if user.is_admin else 'user'
            
            web_logger.info(f"User {email} logged in via bypass code")
            flash('Login successful!', 'success')
            return redirect(url_for('dashboard'))
        
        # GET request - show form
        return render_template('bypass_wp.html')
        
    except Exception as e:
        web_logger.error(f"Bypass login error: {str(e)}", exc_info=True)
        flash(f'Login error: {str(e)}', 'error')
        return render_template('bypass_wp.html')

@app.route('/dashboard')
@login_required
def dashboard():
    """Dashboard page."""
    stats = batch_manager.get_stats()
    recent_jobs = batch_manager.get_recent_jobs(5)
    
    return render_template('dashboard.html',
                         user_email=session['user_email'],
                         user_role=session.get('user_role', 'user'),
                         stats=stats,
                         recent_jobs=recent_jobs)

@app.route('/new-batch')
@login_required
def new_batch():
    """New batch creation page."""
    return render_template('new_batch.html',
                         user_email=session['user_email'],
                         user_role=session.get('user_role', 'user'))

@app.route('/history')
@login_required
def history():
    """Processing history page (data from permanent batch_job_history, not dashboard_jobs)."""
    page = request.args.get('page', 1, type=int)
    per_page = 10
    
    # Data from batch_job_history (never pruned)
    jobs, total_jobs = batch_job_history_storage.get_history_paginated(
        offset=(page - 1) * per_page,
        limit=per_page,
    )
    total_pages = (total_jobs + per_page - 1) // per_page if total_jobs else 0
    page = max(1, min(page, total_pages)) if total_pages > 0 else 1
    # Refetch correct page if request was out of range
    if page != request.args.get('page', 1, type=int):
        jobs, _ = batch_job_history_storage.get_history_paginated(
            offset=(page - 1) * per_page,
            limit=per_page,
        )
    
    # Default date range for CSV form (e.g. last 30 days)
    today = datetime.now().date()
    start_date_default = (today - timedelta(days=30)).isoformat()
    end_date_default = today.isoformat()
    
    return render_template('history.html',
                         user_email=session['user_email'],
                         user_role=session.get('user_role', 'user'),
                         jobs=jobs,
                         start_date=start_date_default,
                         end_date=end_date_default,
                         pagination={
                             'page': page,
                             'per_page': per_page,
                             'total_pages': total_pages,
                             'total_jobs': total_jobs,
                             'has_prev': page > 1,
                             'has_next': page < total_pages
                         })

@app.route('/export-history')
@login_required
def export_history():
    """Export processing history as CSV with date filtering (from batch_job_history)."""
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    
    # Data from batch_job_history (never pruned)
    all_jobs = batch_job_history_storage.get_all_history_jobs()
    
    # Filter jobs by date if dates are provided
    if start_date and end_date:
        try:
            start_dt = datetime.strptime(start_date, '%Y-%m-%d')
            end_dt = datetime.strptime(end_date, '%Y-%m-%d') + timedelta(days=1)  # Include end date
            
            filtered_jobs = []
            for job in all_jobs:
                try:
                    # Handle different ISO format variations
                    created_at_str = job.get('created_at', '')
                    if not created_at_str:
                        continue
                        
                    # Remove timezone info if present and parse
                    if created_at_str.endswith('Z'):
                        created_at_str = created_at_str[:-1]  # Remove Z
                    elif '+' in created_at_str:
                        created_at_str = created_at_str.split('+')[0]  # Remove timezone offset
                    
                    job_created = datetime.fromisoformat(created_at_str)
                    
                    # Compare only the date part
                    if start_dt.date() <= job_created.date() < end_dt.date():
                        filtered_jobs.append(job)
                except (ValueError, TypeError) as e:
                    web_logger.warning(f"Error parsing job date {job.get('created_at', '')}: {e}")
                    continue
                    
            jobs = filtered_jobs
            web_logger.info(f"Filtered {len(jobs)} jobs from {len(all_jobs)} total jobs for date range {start_date} to {end_date}")
        except ValueError as e:
            # If date parsing fails, use all jobs
            jobs = all_jobs
            web_logger.warning(f"Invalid date format in export_history: start_date={start_date}, end_date={end_date}, error={e}")
    else:
        jobs = all_jobs
    
    # Create CSV data
    output = io.StringIO()
    writer = csv.writer(output)
    
    # Write header
    writer.writerow([
        'Batch ID', 'Name', 'Status', 'User', 'Model Image', 'Swatch Image',
        'Instructions', 'Quantity', 'Created', 'Updated', 'Images Generated', 'Progress', 'Error Message'
    ])
    
    # Write data
    if jobs:
        for job in jobs:
            # Count generated images
            generated_count = len(job.get('generated_images', []))
            
            writer.writerow([
                job.get('id', ''),  # Use 'id' instead of 'batch_id' to match the data structure
                job.get('name', ''),
                job.get('status', ''),
                job.get('user_email', ''),
                job.get('model', {}).get('name', ''),
                job.get('swatch', {}).get('name', ''),
                job.get('instructions', ''),
                job.get('quantity', ''),
                job.get('created_at', ''),
                job.get('updated_at', ''),  # Use 'updated_at' instead of 'completed_at'
                generated_count,
                job.get('progress', 0),
                job.get('error_message', '')
            ])
    else:
        # Write a row indicating no data found
        writer.writerow(['No jobs found for the selected date range'])
    
    web_logger.info(f"CSV export completed: {len(jobs)} jobs exported")
    
    output.seek(0)
    
    # Create filename with date range if filtering
    if start_date and end_date:
        filename = f"fabric_fusion_history_{start_date}_to_{end_date}.csv"
    else:
        filename = f"fabric_fusion_history_{datetime.now().strftime('%Y%m%d')}.csv"
    
    web_logger.info(f"User {session['user_email']} exported history from {start_date} to {end_date}")
    
    return Response(
        output.getvalue(),
        mimetype='text/csv',
        headers={'Content-Disposition': f'attachment; filename={filename}'}
    )

@app.route('/review-results/<batch_id>')
@login_required
def review_results(batch_id):
    """Review results for a specific batch."""
    job = batch_manager.get_job(batch_id)
    if not job:
        flash('Batch not found.', 'error')
        return redirect(url_for('history'))
    
    # Get base instruction if instruction_id is available
    base_instruction = None
    if job.get('instruction_id'):
        base_instruction = instructions_manager.get_instruction(job['instruction_id'])
    
    return render_template('review_results.html',
                         user_email=session['user_email'],
                         user_role=session.get('user_role', 'user'),
                         job=job,
                         base_instruction=base_instruction)

# Image validation functions
def validate_image_file(file_path, file_size, max_width=None, max_height=None, min_width=None, min_height=None):
    """Validate image file size and dimensions."""
    try:
        # Check file size
        if file_size > CONFIG.MAX_IMAGE_FILE_SIZE_BYTES:
            return False, f"Image file size ({file_size / (1024*1024):.1f}MB) exceeds maximum allowed size ({CONFIG.MAX_IMAGE_FILE_SIZE_BYTES / (1024*1024):.1f}MB)"
        
        # Check if it's an image file
        from PIL import Image
        try:
            with Image.open(file_path) as img:
                width, height = img.size
                
                # Check minimum dimensions
                if min_width and width < min_width:
                    return False, f"Image width ({width}px) is below minimum required ({min_width}px)"
                if min_height and height < min_height:
                    return False, f"Image height ({height}px) is below minimum required ({min_height}px)"
                
                # Check maximum dimensions
                if max_width and width > max_width:
                    return False, f"Image width ({width}px) exceeds maximum allowed ({max_width}px)"
                if max_height and height > max_height:
                    return False, f"Image height ({height}px) exceeds maximum allowed ({max_height}px)"
                
                return True, "Valid"
        except Exception as e:
            return False, f"Invalid image file: {str(e)}"
    except Exception as e:
        return False, f"Error validating image: {str(e)}"

def get_image_dimensions(file_path):
    """Get image dimensions without validation."""
    try:
        from PIL import Image
        with Image.open(file_path) as img:
            return img.size  # Returns (width, height)
    except Exception:
        return None, None

# API Routes
@app.route('/api/upload', methods=['POST'])
@login_required
def upload_file():
    """Handle file uploads."""
    try:
        if 'file' not in request.files:
            return jsonify({'success': False, 'error': 'No file provided'}), 400
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({'success': False, 'error': 'No file selected'}), 400
        
        # Check content length header for file size before processing
        content_length = request.content_length
        max_size = app.config.get('MAX_CONTENT_LENGTH', 16 * 1024 * 1024)
        if content_length and content_length > max_size:
            web_logger.warning(f"File upload rejected: content_length {content_length} exceeds max {max_size}")
            return jsonify({
                'success': False,
                'error': f'File too large ({content_length / (1024*1024):.1f}MB). Maximum file size is {max_size / (1024*1024):.0f}MB.'
            }), 413
        
        web_logger.info(f"Attempting to upload file: {file.filename} (size: {content_length} bytes)")
        if file and allowed_file(file.filename):
            # Generate unique filename
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f"{timestamp}_{secure_filename(file.filename)}"
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            
            # Save file first to get file size
            file.save(filepath)
            file_size = os.path.getsize(filepath)
            
            # Check if it's an image file and validate dimensions
            file_ext = file.filename.rsplit('.', 1)[1].lower() if '.' in file.filename else ''
            if file_ext in {'png', 'jpg', 'jpeg', 'webp'}:
                is_valid, error_msg = validate_image_file(
                    filepath, 
                    file_size,
                    max_width=CONFIG.MODEL_MAX_WIDTH_PIXELS,  # Use model limits as default
                    max_height=CONFIG.MODEL_MAX_HEIGHT_PIXELS,
                    min_width=CONFIG.MIN_IMAGE_WIDTH_PIXELS,
                    min_height=CONFIG.MIN_IMAGE_HEIGHT_PIXELS
                )
                if not is_valid:
                    # Delete the invalid file
                    os.remove(filepath)
                    web_logger.warning(f"Image validation failed for {file.filename}: {error_msg}")
                    return jsonify({'error': error_msg}), 400
            
            web_logger.info(f"User {session['user_email']} uploaded file: {filename}")
            
            # Ensure URL is properly formatted (remove any double slashes, ensure it starts with /)
            url = f'/uploads/{filename}'.replace('//', '/')
            if not url.startswith('/'):
                url = '/' + url
            
            return jsonify({
                'success': True,
                'filename': filename,
                'url': url,
                'file_size': file_size
            })
        else:
            return jsonify({'success': False, 'error': 'Invalid file type'}), 400
            
    except RequestEntityTooLarge:
        # This should be caught by the error handler, but just in case
        max_size = app.config.get('MAX_CONTENT_LENGTH', 16 * 1024 * 1024)
        return jsonify({
            'success': False,
            'error': f'File too large. Maximum file size is {max_size / (1024*1024):.0f}MB.'
        }), 413
    except Exception as e:
        web_logger.error(f"Error uploading file: {str(e)}", exc_info=True)
        return jsonify({'success': False, 'error': f'Upload failed: {str(e)}'}), 500

@app.route('/api/create-batch', methods=['POST'])
@login_required
def create_batch():
    """Create a new batch job."""
    try:
        data = request.get_json()
        web_logger.info(f"Received batch creation data: {data}")
        
        # Check if this is the new library-based format or old file upload format
        if 'model_ids' in data and 'swatch_combo_ids' in data:
            # New matrix format
            return create_batch_from_library(data)
        elif 'model_id' in data and 'swatch_combo_ids' in data:
            # Legacy single model format
            return create_batch_from_library(data)
        else:
            # Legacy file upload format
            return create_batch_from_uploads(data)
        
    except Exception as e:
        web_logger.error(f"Error creating batch: {str(e)}", exc_info=True)
        return jsonify({'error': str(e)}), 500

def create_matrix_batch(data):
    """Create a single batch with matrix generation (multiple models × multiple swatch combos)."""
    try:
        # Validate required fields for matrix format
        required_fields = ['batch_name', 'model_ids', 'swatch_combo_ids', 'instruction_id', 'initial_attempts']
        for field in required_fields:
            if field not in data or data[field] is None:
                web_logger.warning(f"Missing or null required field '{field}' in matrix batch creation request")
                return jsonify({'error': f'Missing or invalid required field: {field}'}), 400
        
        # Validate and parse input parameters
        try:
            images_per_combination = int(data.get('initial_attempts', 1))
            if images_per_combination <= 0 or images_per_combination > 100:
                return jsonify({'error': 'Invalid initial_attempts value. Must be between 1 and 100.'}), 400
        except (ValueError, TypeError):
            return jsonify({'error': 'Invalid initial_attempts value. Must be a valid number.'}), 400
        
        # Get models data from database
        models = []
        for model_id in data['model_ids']:
            model = models_manager.get_model(model_id)
            if not model:
                return jsonify({'error': f'Model {model_id} not found'}), 404
            models.append(model)
        
        # Get swatch combo data from database
        swatch_combos = []
        for combo_id in data['swatch_combo_ids']:
            combo = swatch_cad_manager.get_combo(combo_id)
            if not combo:
                return jsonify({'error': f'Swatch combo {combo_id} not found'}), 404
            swatch_combos.append(combo)
        
        # Get instruction data
        instruction = instructions_manager.get_instruction(data['instruction_id'])
        if not instruction:
            return jsonify({'error': 'Instruction not found'}), 404
        
        # Combine instruction text with special instructions
        full_instructions = instruction.text
        if data.get('special_instructions'):
            full_instructions += f"\n\nAdditional instructions: {data['special_instructions']}"
        
        # Calculate total images: models × swatch_combos × images_per_combination
        total_combinations = len(models) * len(swatch_combos)
        total_images = total_combinations * images_per_combination
        
        web_logger.info(f"Matrix batch: {len(models)} models × {len(swatch_combos)} swatch combos × {images_per_combination} images = {total_images} total images")

        force_override = bool(data.get('force_override', False))

        # Check image limits (skip when user has explicitly overridden the warning)
        if not force_override:
            try:
                daily_remaining, monthly_remaining = batch_manager.dashboard_storage.check_image_limits(session['user_email'])
                if total_images > daily_remaining:
                    return jsonify({
                        'error': f'Insufficient daily image limit. Requested: {total_images}, Available: {daily_remaining}',
                        'limit_exceeded': True,
                        'limit_type': 'daily',
                    }), 429
                if total_images > monthly_remaining:
                    return jsonify({
                        'error': f'Insufficient monthly image limit. Requested: {total_images}, Available: {monthly_remaining}',
                        'limit_exceeded': True,
                        'limit_type': 'monthly',
                    }), 429
            except Exception as e:
                web_logger.error(f"Error checking image limits: {str(e)}", exc_info=True)
                return jsonify({'error': 'Failed to check image limits'}), 500
        
        # Create matrix combinations
        matrix_combinations = []
        for model in models:
            for combo in swatch_combos:
                matrix_combinations.append({
                    'model': {
                        'id': model.id,
                        'name': model.name,
                        'file_path': model.file_path,
                        'file_url': model.file_url
                    },
                    'swatch_combo': {
                        'id': combo.id,
                        'name': combo.name,
                        'swatch_image_path': combo.swatch_image_path,
                        'swatch_image_url': combo.swatch_image_url,
                        'cad_image_path': combo.cad_image_path,
                        'cad_image_url': combo.cad_image_url
                    },
                    'images_count': images_per_combination
                })
        
        # Create a single batch with all matrix combinations
        batch_id = str(uuid.uuid4())
        
        # Create the batch job with matrix data
        batch_data = {
            'batch_id': batch_id,
            'name': data['batch_name'],
            'user_email': session['user_email'],
            'status': 'pending',
            'created_at': datetime.now().isoformat(),
            'updated_at': datetime.now().isoformat(),
            'progress': 0,
            'model_image': {
                'name': f"Matrix ({len(models)} models)",
                'path': models[0].file_path if models else '',  # Use first model as placeholder
                'url': models[0].file_url if models else ''    # Use first model as placeholder
            },
            'swatch_image': {
                'name': f"Matrix ({len(swatch_combos)} combos)",
                'path': swatch_combos[0].swatch_image_path if swatch_combos else '',  # Use first combo as placeholder
                'url': swatch_combos[0].swatch_image_url if swatch_combos else ''    # Use first combo as placeholder
            },
            'cad_design': {
                'name': f"Matrix ({len(swatch_combos)} combos)",
                'path': swatch_combos[0].cad_image_path if swatch_combos else '',  # Use first combo as placeholder
                'url': swatch_combos[0].cad_image_url if swatch_combos else ''    # Use first combo as placeholder
            },
            'instructions': full_instructions,
            'instruction_id': data['instruction_id'],
            'quantity': total_images,
            'timeout_minutes': 4,
            'generated_images': [],
            'error_message': None,
            'matrix_combinations': matrix_combinations  # Store matrix data
        }
        
        # Save the batch to database
        success = batch_manager.dashboard_storage.create_job(
            batch_id=batch_data['batch_id'],
            name=batch_data['name'],
            model_image=batch_data['model_image'],
            swatch_image=batch_data['swatch_image'],
            cad_design=batch_data['cad_design'],
            instructions=batch_data['instructions'],
            quantity=batch_data['quantity'],
            user_email=batch_data['user_email'],
            timeout_minutes=batch_data['timeout_minutes'],
            instruction_id=batch_data['instruction_id'],
            matrix_combinations=batch_data['matrix_combinations']
        )
        
        if success:
            # Queue the batch for processing
            batch_manager.queue_for_processing(batch_id)
            
            web_logger.info(f"Matrix batch created: {batch_id} with {total_combinations} combinations, {total_images} total images")
            
            return jsonify({
                'success': True,
                'batch_id': batch_id,
                'total_combinations': total_combinations,
                'total_images': total_images,
                'matrix_info': {
                    'models_count': len(models),
                    'swatch_combos_count': len(swatch_combos),
                    'images_per_combination': images_per_combination
                }
            })
        else:
            return jsonify({'error': 'Failed to create matrix batch'}), 500
            
    except Exception as e:
        web_logger.error(f"Error creating matrix batch: {str(e)}", exc_info=True)
        return jsonify({'error': str(e)}), 500

def create_batch_from_library(data):
    """Create batch from library selections - always uses matrix generation."""
    try:
        # Always use matrix generation - check for model_ids
        if 'model_ids' in data and 'swatch_combo_ids' in data:
            return create_matrix_batch(data)
        
        # Legacy single model support - convert to matrix format
        if 'model_id' in data and 'swatch_combo_ids' in data:
            # Convert single model to array for matrix generation
            data['model_ids'] = [data['model_id']]
            return create_matrix_batch(data)
        
        # If neither format is provided, return error
        return jsonify({'error': 'Missing required fields: model_ids or model_id, swatch_combo_ids'}), 400
            
    except Exception as e:
        web_logger.error(f"Error in create_batch_from_library: {str(e)}", exc_info=True)
        return jsonify({'error': str(e)}), 500

def create_batch_from_uploads(data):
    """Create batch from file uploads (legacy format)."""
    try:
        # Validate required fields for upload format
        required_fields = ['batch_name', 'model_image', 'swatch_image', 'cad_design', 'instructions', 'initial_attempts']
        for field in required_fields:
            if field not in data or data[field] is None:
                web_logger.warning(f"Missing or null required field '{field}' in batch creation request")
                return jsonify({'error': f'Missing or invalid required field: {field}'}), 400
        
        # Validate and parse input parameters
        try:
            batch_image_count = int(data.get('initial_attempts', 1))
            if batch_image_count <= 0 or batch_image_count > 100:
                return jsonify({'error': 'Invalid initial_attempts value. Must be between 1 and 100.'}), 400
        except (ValueError, TypeError):
            return jsonify({'error': 'Invalid initial_attempts value. Must be a valid number.'}), 400
        
        force_override = bool(data.get('force_override', False))

        # Create batch job with atomic limit checking
        try:
            # Construct image data dictionaries from filenames
            model_image_data = {
                'name': data['model_image'],
                'path': str(Path(CONFIG["UPLOAD_FOLDER"]) / data['model_image']),
                'url': f'/uploads/{data["model_image"]}'
            }

            swatch_image_data = {
                'name': data['swatch_image'],
                'path': str(Path(CONFIG["UPLOAD_FOLDER"]) / data['swatch_image']),
                'url': f'/uploads/{data["swatch_image"]}'
            }

            # Handle CAD design if provided
            cad_design_data = {
                'name': data['cad_design'],
                'path': str(Path(CONFIG["UPLOAD_FOLDER"]) / data['cad_design']),
                'url': f'/uploads/{data["cad_design"]}'
            }

            batch_id = batch_manager.dashboard_storage.create_batch_with_atomic_limits(
                user_email=session['user_email'],
                batch_image_count=batch_image_count,
                bypass_limits=force_override,
                batch_id=str(uuid.uuid4()),
                name=data['batch_name'],
                model_image=model_image_data,
                swatch_image=swatch_image_data,
                cad_design=cad_design_data,
                instructions=data['instructions'],
                quantity=batch_image_count,
                timeout_minutes=4
            )
        except ValueError as e:
            err_str = str(e).lower()
            if "daily limit" in err_str:
                return jsonify({'error': str(e), 'limit_exceeded': True, 'limit_type': 'daily'}), 429
            elif "monthly limit" in err_str:
                return jsonify({'error': str(e), 'limit_exceeded': True, 'limit_type': 'monthly'}), 429
            else:
                return jsonify({'error': str(e)}), 400
        except Exception as e:
            web_logger.error(f"Error creating batch with atomic limits: {str(e)}", exc_info=True)
            return jsonify({'error': 'Failed to create batch. Please try again.'}), 500
        
        # Add to queue for processing (or start immediately if queue disabled)
        queue_position = batch_manager.queue_for_processing(batch_id)
        
        if queue_position > 0:
            web_logger.info(f"User {session['user_email']} created batch {batch_id} - queued at position {queue_position}")
        else:
            web_logger.info(f"User {session['user_email']} created batch {batch_id} - started immediately or failed")
        
        response_data = {
            'success': True,
            'batch_id': batch_id
        }
        
        # Add queue position if applicable
        if queue_position > 0:
            response_data['queue_position'] = queue_position
        
        return jsonify(response_data)
        
    except Exception as e:
        web_logger.error(f"Error creating batch from uploads: {str(e)}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/batch/<batch_id>/status')
@login_required
def get_batch_status(batch_id):
    """Get the status of a batch job."""
    try:
        job = batch_manager.get_job(batch_id)
        if not job:
            return jsonify({'error': 'Job not found'}), 404
        
        return jsonify(job)
        
    except Exception as e:
        web_logger.error(f"Error getting batch status for {batch_id}: {str(e)}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/batch/<batch_id>/toggle-favorite', methods=['POST'])
@login_required
def toggle_favorite(batch_id):
    """Toggle favorite status of an image."""
    try:
        data = request.get_json()
        image_id = data.get('image_id')
        
        if not image_id:
            return jsonify({'error': 'Missing image_id'}), 400
        
        result = batch_manager.toggle_favorite(batch_id, image_id)
        return jsonify({'success': result})
        
    except Exception as e:
        web_logger.error(f"Error toggling favorite for batch {batch_id}: {str(e)}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/batch/<batch_id>/retry', methods=['POST'])
@login_required
def retry_batch(batch_id):
    """Retry a failed batch."""
    try:
        success = batch_manager.retry_batch(batch_id)
        if success:
            web_logger.info(f"User {session['user_email']} retried batch {batch_id}")
            return jsonify({'success': True})
        else:
            web_logger.warning(f"User {session['user_email']} hit image limit when trying to retry batch {batch_id}")
            return jsonify({
                'success': False, 
                'error': 'Image limit exceeded. Cannot retry this batch.'
            }), 400
        
    except Exception as e:
        web_logger.error(f"Error retrying batch {batch_id}: {str(e)}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/user/image-usage')
@login_required
def get_user_image_usage():
    """Get current user's image usage statistics."""
    try:
        from src.config_apply import CONFIG
        
        # Get current usage
        images_today = batch_manager.dashboard_storage.count_user_images_today(session['user_email'])
        images_this_month = batch_manager.dashboard_storage.count_user_images_this_month(session['user_email'])

        return jsonify({
            'success': True,
            'images_today': images_today,
            'images_this_month': images_this_month,
            'daily_limit': CONFIG.MAX_IMAGES_PER_USER_PER_DAY,
            'monthly_limit': CONFIG.MAX_TOTAL_IMAGES_PER_USER,
            'remaining_today': CONFIG.MAX_IMAGES_PER_USER_PER_DAY - images_today,
            'remaining_this_month': CONFIG.MAX_TOTAL_IMAGES_PER_USER - images_this_month,
        })
        
    except Exception as e:
        web_logger.error(f"Error getting image usage for user {session['user_email']}: {str(e)}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/batch/<batch_id>/generate-more', methods=['POST'])
@login_required
def generate_more(batch_id):
    """Generate additional images for a batch."""
    try:
        data = request.get_json()
        quantity = data.get('quantity', 1)
        
        success = batch_manager.generate_more(batch_id, quantity)
        if success:
            web_logger.info(f"User {session['user_email']} requested {quantity} more images for batch {batch_id}")
            return jsonify({'success': True})
        else:
            web_logger.warning(f"User {session['user_email']} hit image limit when requesting {quantity} more images for batch {batch_id}")
            return jsonify({
                'success': False, 
                'error': 'Image limit exceeded. Cannot generate additional images.'
            }), 400
        
    except Exception as e:
        web_logger.error(f"Error generating more images for batch {batch_id}: {str(e)}", exc_info=True)
        return jsonify({'error': str(e)}), 500

# Queue Management API Routes
@app.route('/api/queue/status')
@login_required
def get_queue_status():
    """Get current queue status."""
    try:
        queue_status = batch_manager.get_queue_status()
        return jsonify({
            'success': True,
            'queue': queue_status
        })
    except Exception as e:
        web_logger.error(f"Error getting queue status: {str(e)}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/queue/stats')
@login_required
def get_queue_stats():
    """Get queue statistics."""
    try:
        if batch_manager.queue_manager:
            stats = batch_manager.queue_manager.get_queue_stats()
        else:
            stats = {'queued': 0, 'running': 0, 'total_in_progress': 0}
        
        return jsonify({
            'success': True,
            'stats': stats
        })
    except Exception as e:
        web_logger.error(f"Error getting queue stats: {str(e)}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/batch/<batch_id>/queue-position')
@login_required
def get_batch_queue_position(batch_id):
    """Get the queue position of a specific batch."""
    try:
        position = batch_manager.get_queue_position(batch_id)
        return jsonify({
            'success': True,
            'batch_id': batch_id,
            'queue_position': position
        })
    except Exception as e:
        web_logger.error(f"Error getting queue position for batch {batch_id}: {str(e)}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/batch/<batch_id>/remove-from-queue', methods=['POST'])
@login_required
def remove_batch_from_queue(batch_id):
    """Remove a batch from the queue."""
    try:
        success = batch_manager.remove_from_queue(batch_id)
        if success:
            web_logger.info(f"User {session['user_email']} removed batch {batch_id} from queue")
            return jsonify({
                'success': True,
                'message': 'Batch removed from queue'
            })
        else:
            return jsonify({
                'success': False,
                'error': 'Failed to remove batch from queue or batch not in queue'
            }), 400
    except Exception as e:
        web_logger.error(f"Error removing batch {batch_id} from queue: {str(e)}", exc_info=True)
        return jsonify({'error': str(e)}), 500

# User Management Routes
@app.route('/user-management')
@login_required
def user_management():
    """User management page - admin only."""
    user_role = session.get('user_role', 'user')
    if user_role != 'admin':
        flash('Access denied. Admin privileges required.', 'error')
        return redirect(url_for('dashboard'))
    
    users = user_manager.get_all_users()
    return render_template('user_management.html', 
                         user_email=session['user_email'],
                         user_role=user_role,
                         users=users)

@app.route('/api/users', methods=['GET'])
@login_required
def api_get_users():
    """Get all users (admin only)."""
    user_role = session.get('user_role', 'user')
    if user_role != 'admin':
        return jsonify({'error': 'Admin privileges required'}), 403
    
    try:
        users = user_manager.get_all_users()
        return jsonify({'users': [user.to_dict() for user in users]})
        
    except Exception as e:
        web_logger.error(f"Error getting users: {str(e)}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/users/<email>', methods=['GET'])
@login_required
def api_get_user(email):
    """Get a specific user (admin only)."""
    user_role = session.get('user_role', 'user')
    if user_role != 'admin':
        return jsonify({'error': 'Admin privileges required'}), 403
    
    try:
        user = user_manager.get_user(email)
        if not user:
            return jsonify({'success': False, 'error': 'User not found'}), 404
        
        return jsonify({
            'success': True,
            'user': user.to_dict()
        })
        
    except Exception as e:
        web_logger.error(f"Error getting user {email}: {str(e)}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/users', methods=['POST'])
@login_required
def api_create_user():
    """Create a new user (admin only)."""
    user_role = session.get('user_role', 'user')
    if user_role != 'admin':
        return jsonify({'error': 'Admin privileges required'}), 403
    
    try:
        data = request.get_json()
        
        # Validate required fields
        if 'email' not in data:
            return jsonify({'error': 'Missing required field: email'}), 400
        
        # Create user
        user = user_manager.create_user(
            email=data['email'],
            is_admin=data.get('role', 'user') == 'admin'
        )
        
        if user:
            web_logger.info(f"Admin {session['user_email']} created user {data['email']}")
            return jsonify({'success': True, 'user': user.to_dict()})
        else:
            return jsonify({'error': 'Failed to create user'}), 400
        
    except Exception as e:
        web_logger.error(f"Error creating user: {str(e)}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/users/<email>', methods=['PUT'])
@login_required
def api_update_user(email):
    """Update a user (admin only)."""
    user_role = session.get('user_role', 'user')
    if user_role != 'admin':
        return jsonify({'error': 'Admin privileges required'}), 403
    
    try:
        data = request.get_json()
        
        # Convert role to is_admin
        is_admin = data.get('role') == 'admin'
        is_active = data.get('is_active', True)
        
        # Update user
        user = user_manager.update_user(
            email=email,
            is_admin=is_admin,
            is_active=is_active
        )
        
        if user:
            web_logger.info(f"Admin {session['user_email']} updated user {email}")
            return jsonify({
                'success': True,
                'user': user.to_dict()
            })
        else:
            return jsonify({
                'success': False,
                'error': 'User not found'
            }), 404
        
    except Exception as e:
        web_logger.error(f"Error updating user {email}: {str(e)}", exc_info=True)
        return jsonify({'error': str(e)}), 500

# ngrok status endpoint
@app.route('/api/ngrok-status')
def ngrok_status():
    """API endpoint to check ngrok status."""
    try:
        import requests
        response = requests.get('http://localhost:4040/api/tunnels', timeout=2)
        if response.status_code == 200:
            data = response.json()
            tunnels = data.get('tunnels', [])
            
            # Check if any tunnel is forwarding to our port
            app_port = CONFIG.PORT
            for tunnel in tunnels:
                addr = tunnel.get('config', {}).get('addr', '')
                if f':{app_port}' in addr:
                    return jsonify({
                        'ngrok_running': True,
                        'port_match': True,
                        'public_url': tunnel.get('public_url'),
                        'app_port': app_port
                    })
            
            return jsonify({
                'ngrok_running': True,
                'port_match': False,
                'public_url': None,
                'app_port': app_port
            })
        else:
            return jsonify({
                'ngrok_running': False,
                'port_match': False,
                'public_url': None,
                'app_port': CONFIG.PORT
            })
    except:
        return jsonify({
            'ngrok_running': False,
            'port_match': False,
            'public_url': None,
            'app_port': CONFIG.PORT
        })

# Purge page (admin only) - single page with purge button
@app.route('/purge')
@login_required
def purge_page():
    """Single page with purge button (admin only)."""
    user_role = session.get('user_role', 'user')
    if user_role != 'admin':
        flash('Access denied. Admin privileges required.', 'error')
        return redirect(url_for('dashboard'))
    return render_template('purge.html', user_email=session['user_email'], user_role=user_role)

# Purging service status endpoint
@app.route('/api/purge-status')
@login_required
def purge_status():
    """API endpoint to check purging service status."""
    try:
        status = purging_service.get_status()
        return jsonify({
            'success': True,
            'status': status
        })
    except Exception as e:
        web_logger.error(f"Error getting purge status: {str(e)}", exc_info=True)
        return jsonify({'error': str(e)}), 500

# Manual purge endpoint (admin only)
@app.route('/api/purge-now', methods=['POST'])
@login_required
def purge_now():
    """Manually trigger purging (admin only)."""
    user_role = session.get('user_role', 'user')
    if user_role != 'admin':
        return jsonify({'error': 'Admin privileges required'}), 403
    
    try:
        # Manually trigger purge
        success = purging_service.purge_now()
        if success:
            return jsonify({'success': True, 'message': 'Manual purge completed'})
        else:
            return jsonify({'error': 'Purge failed'}), 500
    except Exception as e:
        web_logger.error(f"Error in manual purge: {str(e)}", exc_info=True)
        return jsonify({'error': str(e)}), 500

# Manual usage stats email endpoint (admin only)
@app.route('/api/send-usage-stats-now', methods=['GET'])
@login_required
def send_usage_stats_now():
    """Manually trigger usage stats email (admin only, requires email validation)."""
    user_role = session.get('user_role', 'user')
    if user_role != 'admin':
        return jsonify({'error': 'Admin privileges required'}), 403
    
    # Get required email parameter
    email = request.args.get('email', '').strip()
    
    # Validate email is provided and matches @example.com or @example.org pattern
    if not email or not (email.endswith('@example.com') or email.endswith('@example.org')):
        return jsonify({
            'error': 'The usage stats testing function requires an appropriate email address. Please examine the README for the project for more information.'
        }), 400
    
    # Email is valid, proceed with sending (use the provided email instead of config)
    try:
        from src.utils.send_monthly_usage_stats import send_usage_stats_email
        success = send_usage_stats_email(recipients=[email])
        if success:
            return jsonify({'success': True, 'message': 'Usage stats email sent'})
        else:
            return jsonify({'error': 'Failed to send email'}), 500
    except Exception as e:
        web_logger.error(f"Error sending usage stats: {str(e)}", exc_info=True)
        return jsonify({'error': str(e)}), 500

# Custom static file handler with cache control
@app.route('/static/<path:filename>')
def static_file(filename):
    """Serve static files with proper cache control headers."""
    from flask import make_response
    
    # Check if version parameter is present (cache busting)
    version = request.args.get('v')
    
    # Serve the file
    response = send_from_directory(app.static_folder, filename)
    
    # Set cache headers based on whether version is present and debug mode
    if CONFIG.DEBUG:
        # Development mode: no cache to always get latest
        response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate, max-age=0'
        response.headers['Pragma'] = 'no-cache'
        response.headers['Expires'] = '0'
    elif version:
        # Versioned files: long cache but with must-revalidate
        # The version in URL ensures browser treats different versions as different files
        response.headers['Cache-Control'] = 'public, max-age=86400, must-revalidate'
        response.headers['ETag'] = f'W/"{version}"'
        # Add Last-Modified header based on version (timestamp)
        try:
            import time
            mtime = int(version)
            response.headers['Last-Modified'] = time.strftime('%a, %d %b %Y %H:%M:%S GMT', time.gmtime(mtime))
        except (ValueError, OSError):
            pass
    else:
        # Non-versioned files: shorter cache
        response.headers['Cache-Control'] = 'public, max-age=3600'
    
    # Prevent Cloudflare and other CDNs from caching too aggressively
    response.headers['Vary'] = 'Accept-Encoding'
    
    return response

# Static file routes
@app.route('/uploads/<filename>')
def uploaded_file(filename):
    """Serve uploaded files."""
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

@app.route('/output/<filename>')
def output_file(filename):
    """Serve output files."""
    return send_from_directory(app.config['OUTPUT_FOLDER'], filename)

@app.route('/api/batch/<batch_id>/download-favorites')
@login_required
def download_favorites(batch_id):
    """Download favorited images from a batch as a ZIP file."""
    try:
        job = batch_manager.dashboard_storage.get_job(batch_id)
        if not job:
            return jsonify({'error': 'Batch not found'}), 404
        
        # Get optional combo filter from query parameter
        combo_id = request.args.get('combo_id', type=int)
        
        # Get favorited images, optionally filtered by combo
        all_favorited = [img for img in job.get('generated_images', []) if img.get('is_favorite', False)]
        if combo_id is not None:
            favorited_images = [img for img in all_favorited if img.get('swatch_combo_id') == combo_id]
        else:
            favorited_images = all_favorited
        
        if not favorited_images:
            return jsonify({'error': 'No favorited images found'}), 404
        
        # Create ZIP file in memory
        import zipfile
        import io
        from datetime import datetime
        
        # Format the generation date from created_at
        created_date = datetime.fromisoformat(job['created_at'].replace('Z', '+00:00'))
        generation_date = created_date.strftime('%Y-%m-%d')
        
        # Create filename with new pattern
        batch_name = job['name'].replace(' ', '_')  # Replace spaces with underscores
        zip_filename = f"{generation_date}_{batch_name}_favorite_{batch_id}.zip"
        
        zip_buffer = io.BytesIO()
        with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zip_file:
            for i, image in enumerate(favorited_images):
                # Get the file path from the URL
                filename = image['url'].split('/')[-1]
                file_path = Path(app.config['OUTPUT_FOLDER']) / filename
                
                if file_path.exists():
                    # Extract the chronological index from the image ID (img_{batch_id}_{index})
                    index_part = image['id'].split('_')[-1]
                    try:
                        ref_num = int(index_part) + 1  # Convert to 1-based
                    except (ValueError, IndexError):
                        ref_num = i + 1  # Fallback to enumeration order
                    
                    # Get file extension
                    file_extension = Path(filename).suffix.lstrip('.')
                    if not file_extension:
                        file_extension = 'jpg'  # Default extension
                    
                    # Create new filename with the pattern
                    new_filename = f"{generation_date}_{batch_name}_merged_{ref_num:02d}.{file_extension}"
                    zip_file.write(file_path, new_filename)
        
        zip_buffer.seek(0)
        
        return Response(
            zip_buffer.getvalue(),
            mimetype='application/zip',
            headers={'Content-Disposition': f'attachment; filename={zip_filename}'}
        )
        
    except Exception as e:
        web_logger.error(f"Error downloading favorites for batch {batch_id}: {str(e)}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/batch/<batch_id>/download-image/<image_id>')
@login_required
def download_single_image(batch_id, image_id):
    """Download a single image with the new naming pattern."""
    try:
        job = batch_manager.dashboard_storage.get_job(batch_id)
        if not job:
            return jsonify({'error': 'Batch not found'}), 404
        
        # Find the specific image
        target_image = None
        for image in job.get('generated_images', []):
            if image['id'] == image_id:
                target_image = image
                break
        
        if not target_image:
            return jsonify({'error': 'Image not found'}), 404
        
        # Get the file path from the URL
        filename = target_image['url'].split('/')[-1]
        file_path = Path(app.config['OUTPUT_FOLDER']) / filename
        
        if not file_path.exists():
            return jsonify({'error': 'Image file not found'}), 404
        
        # Format the generation date from created_at
        from datetime import datetime
        created_date = datetime.fromisoformat(job['created_at'].replace('Z', '+00:00'))
        generation_date = created_date.strftime('%Y-%m-%d')
        
        # Create filename with new pattern
        batch_name = job['name'].replace(' ', '_')  # Replace spaces with underscores
        
        # Extract the chronological index from the image ID (img_{batch_id}_{index})
        # The image ID format is "img_{batch_id}_{index}"
        index_part = image_id.split('_')[-1]
        try:
            ref_num = int(index_part) + 1  # Convert to 1-based and zero-pad
        except (ValueError, IndexError):
            ref_num = 1  # Fallback if parsing fails
        
        # Get file extension
        file_extension = Path(filename).suffix.lstrip('.')
        if not file_extension:
            file_extension = 'jpg'  # Default extension
        
        # Create new filename
        new_filename = f"{generation_date}_{batch_name}_merged_{ref_num:02d}.{file_extension}"
        
        return send_file(
            file_path,
            as_attachment=True,
            download_name=new_filename,
            mimetype='image/jpeg'  # Adjust based on actual image type
        )
        
    except Exception as e:
        web_logger.error(f"Error downloading image {image_id} from batch {batch_id}: {str(e)}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/batch/<batch_id>/download-all')
@login_required
def download_all(batch_id):
    """Download all images from a batch as a ZIP file."""
    try:
        job = batch_manager.dashboard_storage.get_job(batch_id)
        if not job:
            return jsonify({'error': 'Batch not found'}), 404
        
        # Get optional combo filter from query parameter
        combo_id = request.args.get('combo_id', type=int)
        
        # Get all images, optionally filtered by combo
        all_images = job.get('generated_images', [])
        if combo_id is not None:
            images = [img for img in all_images if img.get('swatch_combo_id') == combo_id]
        else:
            images = all_images
        
        if not images:
            return jsonify({'error': 'No images found'}), 404
        
        # Create ZIP file in memory
        import zipfile
        import io
        from datetime import datetime
        
        # Format the generation date from created_at
        created_date = datetime.fromisoformat(job['created_at'].replace('Z', '+00:00'))
        generation_date = created_date.strftime('%Y-%m-%d')
        
        # Create filename with new pattern
        batch_name = job['name'].replace(' ', '_')  # Replace spaces with underscores
        zip_filename = f"{generation_date}_{batch_name}_all_{batch_id}.zip"
        
        zip_buffer = io.BytesIO()
        with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zip_file:
            for i, image in enumerate(images):
                # Get the file path from the URL
                filename = image['url'].split('/')[-1]
                file_path = Path(app.config['OUTPUT_FOLDER']) / filename
                
                if file_path.exists():
                    # Extract the chronological index from the image ID (img_{batch_id}_{index})
                    index_part = image['id'].split('_')[-1]
                    try:
                        ref_num = int(index_part) + 1  # Convert to 1-based
                    except (ValueError, IndexError):
                        ref_num = i + 1  # Fallback to enumeration order
                    
                    # Get file extension
                    file_extension = Path(filename).suffix.lstrip('.')
                    if not file_extension:
                        file_extension = 'jpg'  # Default extension
                    
                    # Create new filename with the pattern
                    new_filename = f"{generation_date}_{batch_name}_merged_{ref_num:02d}.{file_extension}"
                    zip_file.write(file_path, new_filename)
        
        zip_buffer.seek(0)
        
        return Response(
            zip_buffer.getvalue(),
            mimetype='application/zip',
            headers={'Content-Disposition': f'attachment; filename={zip_filename}'}
        )
        
    except Exception as e:
        web_logger.error(f"Error downloading all images for batch {batch_id}: {str(e)}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/batch/<batch_id>/toggle-favorite-image/<image_id>', methods=['POST'])
@login_required
def toggle_favorite_image(batch_id, image_id):
    """Toggle favorite status for a specific image in a batch."""
    try:
        data = request.get_json()
        is_favorite = data.get('is_favorite', False)
        
        # Get the job from dashboard storage
        job = batch_manager.dashboard_storage.get_job(batch_id)
        if not job:
            return jsonify({'success': False, 'error': 'Batch not found'}), 404
        
        # Update the favorite status in the generated_images list
        generated_images = job.get('generated_images', [])
        image_found = False
        
        for image in generated_images:
            if image.get('id') == image_id:
                image['is_favorite'] = is_favorite
                image_found = True
                break
        
        if not image_found:
            return jsonify({'success': False, 'error': 'Image not found'}), 404
        
        # Update the job in the database
        web_logger.info(f"Updating favorite status for image {image_id} in batch {batch_id} to {is_favorite}")
        web_logger.info(f"Updated generated_images: {generated_images}")
        
        success = batch_manager.dashboard_storage.update_job(batch_id, generated_images=generated_images)
        
        if success:
            web_logger.info(f"Successfully updated favorite status for image {image_id}")
            return jsonify({'success': True, 'is_favorite': is_favorite})
        else:
            web_logger.error(f"Failed to update favorite status for image {image_id}")
            return jsonify({'success': False, 'error': 'Failed to update favorite status'}), 500
            
    except Exception as e:
        web_logger.error(f"Error toggling favorite for image {image_id} in batch {batch_id}: {str(e)}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500

# New Library Management Routes
@app.route('/models')
@login_required
def models():
    """Models management page."""
    return render_template('models.html',
                         user_email=session['user_email'],
                         user_role=session.get('user_role', 'user'))

@app.route('/swatch-cad')
@login_required
def swatch_cad():
    """Swatch & CAD management page."""
    return render_template('swatch_cad.html',
                         user_email=session['user_email'],
                         user_role=session.get('user_role', 'user'))

@app.route('/custom-instructions')
@login_required
def custom_instructions():
    """Base instructions management page."""
    return render_template('custom_instructions.html',
                         user_email=session['user_email'],
                         user_role=session.get('user_role', 'user'))

@app.route('/tags')
@login_required
def tags():
    """Tags management page."""
    return render_template('tags.html',
                         user_email=session['user_email'],
                         user_role=session.get('user_role', 'user'))

# Tags API Endpoints
@app.route('/api/tags', methods=['GET'])
@login_required
def api_get_tags():
    """Get all tags."""
    try:
        tags = tags_manager.get_all_tags()
        return jsonify({
            'success': True,
            'tags': [tag.to_dict() for tag in tags]
        })
    except Exception as e:
        web_logger.error(f"Error getting tags: {str(e)}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/tags', methods=['POST'])
@login_required
def api_create_tag():
    """Create a new tag."""
    try:
        data = request.get_json()
        if not data or 'name' not in data:
            return jsonify({'success': False, 'error': 'Tag name is required'}), 400
        
        tag_name = data['name'].strip()
        if not tag_name:
            return jsonify({'success': False, 'error': 'Tag name cannot be empty'}), 400
        
        tag = tags_manager.create_tag(tag_name)
        if tag:
            return jsonify({
                'success': True,
                'tag': tag.to_dict()
            })
        else:
            return jsonify({'success': False, 'error': 'Failed to create tag'}), 500
            
    except Exception as e:
        web_logger.error(f"Error creating tag: {str(e)}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/tags/<int:tag_id>', methods=['PUT'])
@login_required
def api_update_tag(tag_id):
    """Update a tag."""
    try:
        data = request.get_json()
        if not data:
            return jsonify({'success': False, 'error': 'No data provided'}), 400
        
        name = data.get('name')
        count = data.get('count')
        
        tag = tags_manager.update_tag(tag_id, name=name, count=count)
        if tag:
            return jsonify({
                'success': True,
                'tag': tag.to_dict()
            })
        else:
            return jsonify({'success': False, 'error': 'Tag not found'}), 404
            
    except Exception as e:
        web_logger.error(f"Error updating tag {tag_id}: {str(e)}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/tags/<int:tag_id>', methods=['DELETE'])
@login_required
def api_delete_tag(tag_id):
    """Delete a tag."""
    try:
        success = tags_manager.delete_tag(tag_id)
        if success:
            return jsonify({'success': True})
        else:
            return jsonify({'success': False, 'error': 'Tag not found'}), 404
            
    except Exception as e:
        web_logger.error(f"Error deleting tag {tag_id}: {str(e)}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/tags/entity/<entity_type>/<entity_id>', methods=['GET'])
@login_required
def api_get_entity_tags(entity_type, entity_id):
    """Get tags for a specific entity."""
    try:
        tags = tags_manager.get_entity_tags(entity_type, entity_id)
        return jsonify({
            'success': True,
            'tags': [tag.to_dict() for tag in tags]
        })
    except Exception as e:
        web_logger.error(f"Error getting entity tags: {str(e)}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/tags/entity/<entity_type>/<entity_id>', methods=['PUT'])
@login_required
def api_update_entity_tags(entity_type, entity_id):
    """Update tags for a specific entity."""
    try:
        data = request.get_json()
        if not data or 'tags' not in data:
            return jsonify({'success': False, 'error': 'Tags array is required'}), 400
        
        tag_names = data['tags']
        if not isinstance(tag_names, list):
            return jsonify({'success': False, 'error': 'Tags must be an array'}), 400
        
        success = tags_manager.update_entity_tags(entity_type, entity_id, tag_names)
        if success:
            # Return updated tags
            tags = tags_manager.get_entity_tags(entity_type, entity_id)
            return jsonify({
                'success': True,
                'tags': [tag.to_dict() for tag in tags]
            })
        else:
            return jsonify({'success': False, 'error': 'Failed to update entity tags'}), 500
            
    except Exception as e:
        web_logger.error(f"Error updating entity tags: {str(e)}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500

# Base Instructions API Endpoints
@app.route('/api/instructions', methods=['GET'])
@login_required
def api_get_instructions():
    """Get all base instructions."""
    try:
        instructions = instructions_manager.get_all_instructions()
        return jsonify({
            'success': True,
            'instructions': [instruction.to_dict() for instruction in instructions]
        })
    except Exception as e:
        web_logger.error(f"Error getting instructions: {str(e)}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/instructions', methods=['POST'])
@login_required
def api_create_instruction():
    """Create a new base instruction."""
    try:
        data = request.get_json()
        if not data or 'title' not in data or 'text' not in data:
            return jsonify({'success': False, 'error': 'Title and text are required'}), 400
        
        title = data['title'].strip()
        text = data['text'].strip()
        
        if not title or not text:
            return jsonify({'success': False, 'error': 'Title and text cannot be empty'}), 400
        
        instruction = instructions_manager.create_instruction(title, text)
        if instruction:
            return jsonify({
                'success': True,
                'instruction': instruction.to_dict()
            })
        else:
            return jsonify({'success': False, 'error': 'Failed to create instruction'}), 500
            
    except Exception as e:
        web_logger.error(f"Error creating instruction: {str(e)}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/instructions/<int:instruction_id>', methods=['GET'])
@login_required
def api_get_instruction(instruction_id):
    """Get a specific instruction by ID."""
    try:
        instruction = instructions_manager.get_instruction(instruction_id)
        if instruction:
            return jsonify({
                'success': True,
                'instruction': instruction.to_dict()
            })
        else:
            return jsonify({'success': False, 'error': 'Instruction not found'}), 404
    except Exception as e:
        web_logger.error(f"Error getting instruction {instruction_id}: {str(e)}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/instructions/<int:instruction_id>', methods=['PUT'])
@login_required
def api_update_instruction(instruction_id):
    """Update a base instruction."""
    try:
        data = request.get_json()
        if not data:
            return jsonify({'success': False, 'error': 'No data provided'}), 400
        
        title = data.get('title')
        text = data.get('text')
        is_active = data.get('is_active')
        
        instruction = instructions_manager.update_instruction(
            instruction_id, 
            title=title, 
            text=text, 
            is_active=is_active
        )
        if instruction:
            return jsonify({
                'success': True,
                'instruction': instruction.to_dict()
            })
        else:
            return jsonify({'success': False, 'error': 'Instruction not found'}), 404
            
    except Exception as e:
        web_logger.error(f"Error updating instruction {instruction_id}: {str(e)}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/instructions/<int:instruction_id>', methods=['DELETE'])
@login_required
def api_delete_instruction(instruction_id):
    """Delete a base instruction (soft delete)."""
    try:
        success = instructions_manager.delete_instruction(instruction_id)
        if success:
            return jsonify({'success': True})
        else:
            return jsonify({'success': False, 'error': 'Instruction not found'}), 404
            
    except Exception as e:
        web_logger.error(f"Error deleting instruction {instruction_id}: {str(e)}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/instructions/search', methods=['GET'])
@login_required
def api_search_instructions():
    """Search instructions by title or text content."""
    try:
        query = request.args.get('q', '').strip()
        if not query:
            return jsonify({'success': False, 'error': 'Search query is required'}), 400
        
        instructions = instructions_manager.search_instructions(query)
        return jsonify({
            'success': True,
            'instructions': [instruction.to_dict() for instruction in instructions]
        })
    except Exception as e:
        web_logger.error(f"Error searching instructions: {str(e)}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500

# Models API endpoints

@app.route('/api/models', methods=['GET'])
@login_required
def api_get_models():
    """Get all models with pagination."""
    try:
        # Get pagination parameters from query string
        page = int(request.args.get('page', 1))
        per_page = int(request.args.get('per_page', 12))
        
        # Validate parameters
        if page < 1:
            page = 1
        if per_page < 1 or per_page > 100:  # Limit max per_page to prevent abuse
            per_page = 12
        
        result = models_manager.get_all_models(page=page, per_page=per_page)
        
        # Add tags and dimensions to each model
        models_with_tags = []
        for model in result['models']:
            model_dict = model.to_dict()
            # Get tags for this model
            try:
                model_tags = tags_manager.get_entity_tags('model', model.id)
                model_dict['tags'] = [tag.name for tag in model_tags]
            except Exception as e:
                web_logger.warning(f"Error loading tags for model {model.id}: {str(e)}")
                model_dict['tags'] = []
            
            # Get image dimensions
            try:
                if model.file_path and os.path.exists(model.file_path):
                    width, height = get_image_dimensions(model.file_path)
                    model_dict['width'] = width
                    model_dict['height'] = height
                else:
                    model_dict['width'] = None
                    model_dict['height'] = None
            except Exception as e:
                web_logger.warning(f"Error getting dimensions for model {model.id}: {str(e)}")
                model_dict['width'] = None
                model_dict['height'] = None
            
            models_with_tags.append(model_dict)
        
        return jsonify({
            'success': True,
            'models': models_with_tags,
            'pagination': result['pagination']
        })
    except Exception as e:
        web_logger.error(f"Error getting models: {str(e)}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/models', methods=['POST'])
@login_required
def api_create_model():
    """Create a new model."""
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({'success': False, 'error': 'No data provided'}), 400
        
        name = data.get('name', '').strip()
        file_path = data.get('file_path', '').strip()
        file_url = data.get('file_url', '').strip()
        file_size = data.get('file_size')
        mime_type = data.get('mime_type', '').strip()
        
        if not name or not file_path or not file_url:
            return jsonify({'success': False, 'error': 'Name, file_path, and file_url are required'}), 400
        
        # Validate URL before creating model
        if file_url and not (file_url.startswith('/') or file_url.startswith('http://') or file_url.startswith('https://')):
            return jsonify({'success': False, 'error': f'Invalid file_url format. URL must start with "/", "http://", or "https://". Got: {file_url[:100]}'}), 400
        
        # Validate model image
        if file_size and file_path:
            full_model_path = os.path.join(CONFIG["UPLOAD_FOLDER"], os.path.basename(file_path))
            if os.path.exists(full_model_path):
                is_valid, error_msg = validate_image_file(
                    full_model_path,
                    file_size,
                    max_width=CONFIG.MODEL_MAX_WIDTH_PIXELS,
                    max_height=CONFIG.MODEL_MAX_HEIGHT_PIXELS,
                    min_width=CONFIG.MIN_IMAGE_WIDTH_PIXELS,
                    min_height=CONFIG.MIN_IMAGE_HEIGHT_PIXELS
                )
                if not is_valid:
                    return jsonify({'success': False, 'error': f'Model image validation failed: {error_msg}'}), 400
        
        # Log the data being sent for debugging
        web_logger.debug(f"Creating model with: name='{name}', file_url='{file_url}'")
        
        model = models_manager.create_model(
            name=name,
            file_path=file_path,
            file_url=file_url,
            file_size=file_size,
            mime_type=mime_type
        )
        
        if model:
            return jsonify({
                'success': True,
                'model': model.to_dict()
            })
        else:
            return jsonify({'success': False, 'error': 'Failed to create model'}), 500
            
    except ValueError as e:
        # ValueError from validation - return user-friendly error
        error_msg = str(e)
        web_logger.warning(f"Validation error creating model: {error_msg}")
        return jsonify({'success': False, 'error': error_msg}), 400
    except Exception as e:
        error_msg = str(e)
        web_logger.error(f"Error creating model: {error_msg}", exc_info=True)
        # Check if this is the pattern matching error
        if "did not match" in error_msg.lower() or "pattern" in error_msg.lower():
            return jsonify({'success': False, 'error': f'Invalid input format detected. Please ensure URLs and filenames are valid. Details: {error_msg}'}), 400
        return jsonify({'success': False, 'error': error_msg}), 500

@app.route('/api/models/<int:model_id>', methods=['GET'])
@login_required
def api_get_model(model_id):
    """Get a specific model."""
    try:
        model = models_manager.get_model(model_id)
        if model:
            return jsonify({
                'success': True,
                'model': model.to_dict()
            })
        else:
            return jsonify({'success': False, 'error': 'Model not found'}), 404
    except Exception as e:
        web_logger.error(f"Error getting model {model_id}: {str(e)}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/models/<int:model_id>', methods=['PUT'])
@login_required
def api_update_model(model_id):
    """Update a model."""
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({'success': False, 'error': 'No data provided'}), 400
        
        name = data.get('name', '').strip()
        is_active = data.get('is_active')
        
        # Validate name if provided
        if name is not None and not name:
            return jsonify({'success': False, 'error': 'Name cannot be empty'}), 400
        
        model = models_manager.update_model(
            model_id=model_id,
            name=name if name else None,
            is_active=is_active
        )
        
        if model:
            return jsonify({
                'success': True,
                'model': model.to_dict()
            })
        else:
            return jsonify({'success': False, 'error': 'Model not found or update failed'}), 404
            
    except Exception as e:
        web_logger.error(f"Error updating model {model_id}: {str(e)}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/models/<int:model_id>', methods=['DELETE'])
@login_required
def api_delete_model(model_id):
    """Delete a model (soft delete)."""
    try:
        success = models_manager.delete_model(model_id)
        if success:
            return jsonify({'success': True})
        else:
            return jsonify({'success': False, 'error': 'Model not found or delete failed'}), 404
    except Exception as e:
        web_logger.error(f"Error deleting model {model_id}: {str(e)}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/models/search', methods=['GET'])
@login_required
def api_search_models():
    """Search models by name."""
    try:
        query = request.args.get('q', '').strip()
        if not query:
            return jsonify({'success': False, 'error': 'Search query is required'}), 400
        
        models = models_manager.search_models(query)
        return jsonify({
            'success': True,
            'models': [model.to_dict() for model in models]
        })
    except Exception as e:
        web_logger.error(f"Error searching models: {str(e)}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500

# Swatch CAD API endpoints

@app.route('/api/swatch-cad', methods=['GET'])
@login_required
def api_get_swatch_cad_combos():
    """Get all swatch CAD combos with pagination."""
    try:
        # Get pagination parameters from query string
        page = int(request.args.get('page', 1))
        per_page = int(request.args.get('per_page', 8))
        
        # Validate parameters
        if page < 1:
            page = 1
        if per_page < 1 or per_page > 100:  # Limit max per_page to prevent abuse
            per_page = 8
        
        result = swatch_cad_manager.get_all_combos(page=page, per_page=per_page)
        
        # Add tags and dimensions to each combo
        combos_with_tags = []
        for combo in result['combos']:
            combo_dict = combo.to_dict()
            # Get tags for this combo
            try:
                combo_tags = tags_manager.get_entity_tags('swatch', combo.id)
                combo_dict['tags'] = [tag.name for tag in combo_tags]
            except Exception as e:
                web_logger.warning(f"Error loading tags for combo {combo.id}: {str(e)}")
                combo_dict['tags'] = []
            
            # Get swatch image dimensions
            try:
                if combo.swatch_image_path and os.path.exists(combo.swatch_image_path):
                    width, height = get_image_dimensions(combo.swatch_image_path)
                    combo_dict['swatch_width'] = width
                    combo_dict['swatch_height'] = height
                else:
                    combo_dict['swatch_width'] = None
                    combo_dict['swatch_height'] = None
            except Exception as e:
                web_logger.warning(f"Error getting swatch dimensions for combo {combo.id}: {str(e)}")
                combo_dict['swatch_width'] = None
                combo_dict['swatch_height'] = None
            
            # Get CAD image dimensions
            try:
                if combo.cad_image_path and os.path.exists(combo.cad_image_path):
                    width, height = get_image_dimensions(combo.cad_image_path)
                    combo_dict['cad_width'] = width
                    combo_dict['cad_height'] = height
                else:
                    combo_dict['cad_width'] = None
                    combo_dict['cad_height'] = None
            except Exception as e:
                web_logger.warning(f"Error getting CAD dimensions for combo {combo.id}: {str(e)}")
                combo_dict['cad_width'] = None
                combo_dict['cad_height'] = None
            
            combos_with_tags.append(combo_dict)
        
        return jsonify({
            'success': True,
            'combos': combos_with_tags,
            'pagination': result['pagination']
        })
    except Exception as e:
        web_logger.error(f"Error getting swatch CAD combos: {str(e)}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/swatch-cad', methods=['POST'])
@login_required
def api_create_swatch_cad_combo():
    """Create a new swatch CAD combo."""
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({'success': False, 'error': 'No data provided'}), 400
        
        name = data.get('name', '').strip()
        swatch_image_path = data.get('swatch_image_path', '').strip()
        swatch_image_url = data.get('swatch_image_url', '').strip()
        cad_image_path = data.get('cad_image_path', '').strip()
        cad_image_url = data.get('cad_image_url', '').strip()
        swatch_file_size = data.get('swatch_file_size')
        cad_file_size = data.get('cad_file_size')
        swatch_mime_type = data.get('swatch_mime_type', '').strip()
        cad_mime_type = data.get('cad_mime_type', '').strip()
        
        if not name or not swatch_image_path or not swatch_image_url:
            return jsonify({'success': False, 'error': 'Name, swatch_image_path, and swatch_image_url are required'}), 400
        
        # Validate swatch image
        if swatch_file_size and swatch_image_path:
            full_swatch_path = os.path.join(CONFIG["UPLOAD_FOLDER"], os.path.basename(swatch_image_path))
            if os.path.exists(full_swatch_path):
                is_valid, error_msg = validate_image_file(
                    full_swatch_path,
                    swatch_file_size,
                    max_width=CONFIG.SWATCH_MAX_WIDTH_PIXELS,
                    max_height=CONFIG.SWATCH_MAX_HEIGHT_PIXELS,
                    min_width=CONFIG.MIN_IMAGE_WIDTH_PIXELS,
                    min_height=CONFIG.MIN_IMAGE_HEIGHT_PIXELS
                )
                if not is_valid:
                    return jsonify({'success': False, 'error': f'Swatch image validation failed: {error_msg}'}), 400
        
        # Validate CAD image if provided
        if cad_file_size and cad_image_path:
            full_cad_path = os.path.join(CONFIG["UPLOAD_FOLDER"], os.path.basename(cad_image_path))
            if os.path.exists(full_cad_path):
                is_valid, error_msg = validate_image_file(
                    full_cad_path,
                    cad_file_size,
                    max_width=CONFIG.CAD_MAX_WIDTH_PIXELS,
                    max_height=CONFIG.CAD_MAX_HEIGHT_PIXELS,
                    min_width=CONFIG.MIN_IMAGE_WIDTH_PIXELS,
                    min_height=CONFIG.MIN_IMAGE_HEIGHT_PIXELS
                )
                if not is_valid:
                    return jsonify({'success': False, 'error': f'CAD image validation failed: {error_msg}'}), 400
        
        # Validate URLs before creating combo
        if swatch_image_url and not (swatch_image_url.startswith('/') or swatch_image_url.startswith('http://') or swatch_image_url.startswith('https://')):
            return jsonify({'success': False, 'error': f'Invalid swatch_image_url format. URL must start with "/", "http://", or "https://". Got: {swatch_image_url[:100]}'}), 400
        
        if cad_image_url and not (cad_image_url.startswith('/') or cad_image_url.startswith('http://') or cad_image_url.startswith('https://')):
            return jsonify({'success': False, 'error': f'Invalid cad_image_url format. URL must start with "/", "http://", or "https://". Got: {cad_image_url[:100]}'}), 400
        
        # Log the data being sent for debugging
        web_logger.debug(f"Creating combo with: name='{name}', swatch_url='{swatch_image_url}', cad_url='{cad_image_url}'")
        
        combo = swatch_cad_manager.create_combo(
            name=name,
            swatch_image_path=swatch_image_path,
            swatch_image_url=swatch_image_url,
            cad_image_path=cad_image_path if cad_image_path else None,
            cad_image_url=cad_image_url if cad_image_url else None,
            swatch_file_size=swatch_file_size,
            cad_file_size=cad_file_size,
            swatch_mime_type=swatch_mime_type,
            cad_mime_type=cad_mime_type
        )
        
        if combo:
            return jsonify({
                'success': True,
                'combo': combo.to_dict()
            })
        else:
            return jsonify({'success': False, 'error': 'Failed to create swatch CAD combo'}), 500
            
    except ValueError as e:
        # ValueError from validation - return user-friendly error
        error_msg = str(e)
        web_logger.warning(f"Validation error creating swatch CAD combo: {error_msg}")
        return jsonify({'success': False, 'error': error_msg}), 400
    except Exception as e:
        error_msg = str(e)
        web_logger.error(f"Error creating swatch CAD combo: {error_msg}", exc_info=True)
        # Check if this is the pattern matching error
        if "did not match" in error_msg.lower() or "pattern" in error_msg.lower():
            return jsonify({'success': False, 'error': f'Invalid input format detected. Please ensure URLs and filenames are valid. Details: {error_msg}'}), 400
        return jsonify({'success': False, 'error': error_msg}), 500

@app.route('/api/swatch-cad/<int:combo_id>', methods=['GET'])
@login_required
def api_get_swatch_cad_combo(combo_id):
    """Get a specific swatch CAD combo."""
    try:
        combo = swatch_cad_manager.get_combo(combo_id)
        if combo:
            return jsonify({
                'success': True,
                'combo': combo.to_dict()
            })
        else:
            return jsonify({'success': False, 'error': 'Swatch CAD combo not found'}), 404
    except Exception as e:
        web_logger.error(f"Error getting swatch CAD combo {combo_id}: {str(e)}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/swatch-cad/<int:combo_id>', methods=['PUT'])
@login_required
def api_update_swatch_cad_combo(combo_id):
    """Update a swatch CAD combo."""
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({'success': False, 'error': 'No data provided'}), 400
        
        name = data.get('name', '').strip()
        is_active = data.get('is_active')
        
        # Validate name if provided
        if name is not None and not name:
            return jsonify({'success': False, 'error': 'Name cannot be empty'}), 400
        
        combo = swatch_cad_manager.update_combo(
            combo_id=combo_id,
            name=name if name else None,
            is_active=is_active
        )
        
        if combo:
            return jsonify({
                'success': True,
                'combo': combo.to_dict()
            })
        else:
            return jsonify({'success': False, 'error': 'Swatch CAD combo not found or update failed'}), 404
            
    except Exception as e:
        web_logger.error(f"Error updating swatch CAD combo {combo_id}: {str(e)}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/swatch-cad/<int:combo_id>', methods=['DELETE'])
@login_required
def api_delete_swatch_cad_combo(combo_id):
    """Delete a swatch CAD combo (soft delete)."""
    try:
        success = swatch_cad_manager.delete_combo(combo_id)
        if success:
            return jsonify({'success': True})
        else:
            return jsonify({'success': False, 'error': 'Swatch CAD combo not found or delete failed'}), 404
    except Exception as e:
        web_logger.error(f"Error deleting swatch CAD combo {combo_id}: {str(e)}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/swatch-cad/search', methods=['GET'])
@login_required
def api_search_swatch_cad_combos():
    """Search swatch CAD combos by name."""
    try:
        query = request.args.get('q', '').strip()
        if not query:
            return jsonify({'success': False, 'error': 'Search query is required'}), 400
        
        combos = swatch_cad_manager.search_combos(query)
        return jsonify({
            'success': True,
            'combos': [combo.to_dict() for combo in combos]
        })
    except Exception as e:
        web_logger.error(f"Error searching swatch CAD combos: {str(e)}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500

# Error handlers


@app.route('/api/migrate/swatch-combo-ids', methods=['POST'])
@login_required
def migrate_swatch_combo_ids():
    """Migrate existing batch images to include swatch_combo_id (admin only)."""
    user_role = session.get('user_role', 'user')
    if user_role != 'admin':
        return jsonify({'error': 'Admin privileges required'}), 403
    
    try:
        from src.web.dashboard_storage import DashboardJobStorage
        from pathlib import Path
        import json
        
        db_path = str(Path(CONFIG["LOG_DIR"]) / 'dashboard_jobs.sqlite')
        storage = DashboardJobStorage(db_path=db_path)
        
        # Get all batches with matrix_combinations
        all_jobs = storage.get_all_jobs()
        matrix_batches = [job for job in all_jobs if job.get('matrix_combinations')]
        
        web_logger.info(f"Migration: Found {len(matrix_batches)} batches with matrix combinations")
        
        updated_count = 0
        total_images_updated = 0
        errors = []
        
        for job in matrix_batches:
            batch_id = job['id']
            matrix_combinations = job.get('matrix_combinations', [])
            generated_images = job.get('generated_images', [])
            
            if not generated_images or not matrix_combinations:
                continue
            
            # Check if any images are missing swatch_combo_id
            needs_update = False
            updated_images = []
            
            for img in generated_images:
                # If image already has swatch_combo_id, keep it
                if img.get('swatch_combo_id'):
                    updated_images.append(img)
                    continue
                
                needs_update = True
                
                # Try to find the combo using combination_info
                combo_id = None
                combination_info = img.get('combination_info', {})
                
                if combination_info:
                    # Method 1: Use swatch_combo_id from combination_info if present
                    combo_id = combination_info.get('swatch_combo_id')
                    
                    # Method 2: Match by swatch_name
                    if not combo_id:
                        swatch_name = combination_info.get('swatch_name')
                        if swatch_name:
                            for combo in matrix_combinations:
                                if combo.get('swatch_combo', {}).get('name') == swatch_name:
                                    combo_id = combo.get('swatch_combo', {}).get('id')
                                    break
                    
                    # Method 3: Match by combination_index
                    if not combo_id:
                        combination_index = combination_info.get('combination_index')
                        if combination_index and combination_index > 0:
                            # combination_index is 1-based, convert to 0-based
                            combo_idx = combination_index - 1
                            if combo_idx < len(matrix_combinations):
                                combo_id = matrix_combinations[combo_idx].get('swatch_combo', {}).get('id')
                
                # If we found a combo_id, add it to the image
                if combo_id:
                    img['swatch_combo_id'] = combo_id
                    # Also ensure combination_info has it
                    if 'combination_info' not in img:
                        img['combination_info'] = {}
                    img['combination_info']['swatch_combo_id'] = combo_id
                else:
                    errors.append(f"Batch {batch_id}: Image {img.get('id', 'unknown')} - Could not determine swatch_combo_id")
                
                updated_images.append(img)
            
            # Update the batch if we made changes
            if needs_update:
                try:
                    # Convert to JSON string for storage
                    storage.update_job(batch_id, generated_images=updated_images)
                    updated_count += 1
                    total_images_updated += len([img for img in updated_images if img.get('swatch_combo_id')])
                    web_logger.info(f"Migration: Updated batch {batch_id}: {len(updated_images)} images")
                except Exception as e:
                    error_msg = f"Batch {batch_id}: {str(e)}"
                    errors.append(error_msg)
                    web_logger.error(f"Migration: Failed to update batch {batch_id}: {e}")
        
        result = {
            'success': True,
            'batches_updated': updated_count,
            'total_batches': len(matrix_batches),
            'total_images_updated': total_images_updated,
            'errors': errors[:10]  # Limit errors to first 10
        }
        
        if errors:
            result['warning'] = f"{len(errors)} errors occurred during migration"
        
        web_logger.info(f"Migration complete: {updated_count}/{len(matrix_batches)} batches updated, {total_images_updated} images updated")
        return jsonify(result)
        
    except Exception as e:
        web_logger.error(f"Migration error: {str(e)}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500

@app.errorhandler(404)
def not_found(e):
    """Handle 404 errors."""
    return render_template('404.html'), 404

if __name__ == '__main__':
    try:
        app.run(debug=True, host='0.0.0.0', port=5000)
    finally:
        # Cleanup on shutdown
        if 'purging_service' in globals():
            purging_service.stop()