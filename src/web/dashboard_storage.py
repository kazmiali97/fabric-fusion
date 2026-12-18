"""
Dashboard job storage for persistent job data separate from database logs.
"""

import sqlite3
from contextlib import contextmanager
import json
import uuid
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional, TYPE_CHECKING
from pathlib import Path

if TYPE_CHECKING:
    from .batch_job_history_storage import BatchJobHistoryStorage


class DashboardJobStorage:
    """Manages persistent storage for dashboard job data."""

    def __init__(self, db_path: str, history_storage: Optional["BatchJobHistoryStorage"] = None):
        """
        Initialize the dashboard job storage.

        Args:
            db_path: Path to the SQLite database file
            history_storage: Optional permanent batch job history (never pruned). When set,
                every create/update is synced to history.
        """
        self.db_path = db_path
        self.history_storage = history_storage
        self._needs_first_email = False
        self._init_database()

    @contextmanager
    def _get_db(self):
        """Yield a SQLite connection; commit on success, rollback on error, always close."""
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

    def _init_database(self):
        """Initialize the database schema."""
        # Ensure directory exists
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)

        with self._get_db() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS dashboard_jobs (
                    batch_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    progress INTEGER DEFAULT 0,
                    user_email TEXT NOT NULL,
                    model_image_name TEXT NOT NULL,
                    model_image_path TEXT NOT NULL,
                    model_image_url TEXT NOT NULL,
                    swatch_image_name TEXT NOT NULL,
                    swatch_image_path TEXT NOT NULL,
                    swatch_image_url TEXT NOT NULL,
                    cad_design_name TEXT NOT NULL,
                    cad_design_path TEXT NOT NULL,
                    cad_design_url TEXT NOT NULL,
                    instructions TEXT,
                    instruction_id INTEGER,  -- Reference to base_instructions table
                    quantity INTEGER NOT NULL,
                    timeout_minutes INTEGER DEFAULT 4,
            generated_images TEXT,  -- JSON array of image objects
            error_message TEXT,
            matrix_combinations TEXT  -- JSON array of matrix combinations
        )
            """)

            # Check for missing columns and add them if they don't exist
            cursor = conn.execute("PRAGMA table_info(dashboard_jobs)")
            columns = [column[1] for column in cursor.fetchall()]

            import logging
            logger = logging.getLogger(__name__)

            if 'timeout_minutes' not in columns:
                logger.info("Adding timeout_minutes column to existing database...")
                conn.execute("ALTER TABLE dashboard_jobs ADD COLUMN timeout_minutes INTEGER DEFAULT 4")

            if 'queue_position' not in columns:
                logger.info("Adding queue_position column to existing database...")
                conn.execute("ALTER TABLE dashboard_jobs ADD COLUMN queue_position INTEGER")

            if 'queued_at' not in columns:
                logger.info("Adding queued_at column to existing database...")
                conn.execute("ALTER TABLE dashboard_jobs ADD COLUMN queued_at TEXT")

            if 'started_at' not in columns:
                logger.info("Adding started_at column to existing database...")
                conn.execute("ALTER TABLE dashboard_jobs ADD COLUMN started_at TEXT")

            if 'instruction_id' not in columns:
                logger.info("Adding instruction_id column to existing database...")
                conn.execute("ALTER TABLE dashboard_jobs ADD COLUMN instruction_id INTEGER")

            if 'matrix_combinations' not in columns:
                logger.info("Adding matrix_combinations column to existing database...")
                conn.execute("ALTER TABLE dashboard_jobs ADD COLUMN matrix_combinations TEXT")

            # Indices — always ensured on startup (idempotent via IF NOT EXISTS)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_user_email ON dashboard_jobs(user_email)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_status ON dashboard_jobs(status)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_created_at ON dashboard_jobs(created_at)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_queue_position ON dashboard_jobs(queue_position)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_queued_at ON dashboard_jobs(queued_at)")

            # Composite indices for limit-checking queries
            conn.execute("CREATE INDEX IF NOT EXISTS idx_dashboard_jobs_user_email_date_status ON dashboard_jobs(user_email, DATE(created_at), status)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_dashboard_jobs_user_email_status ON dashboard_jobs(user_email, status)")

            # Persistent monthly aggregates — never pruned, used by the usage-stats email
            snapshots_is_new = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='monthly_usage_snapshots'"
            ).fetchone() is None

            conn.execute("""
                CREATE TABLE IF NOT EXISTS monthly_usage_snapshots (
                    year INTEGER NOT NULL,
                    month INTEGER NOT NULL,
                    count INTEGER NOT NULL DEFAULT 0,
                    snapshotted_at TEXT NOT NULL,
                    email_sent_at TEXT,
                    PRIMARY KEY (year, month)
                )
            """)

            if snapshots_is_new:
                now = datetime.now().isoformat()
                conn.executemany(
                    "INSERT INTO monthly_usage_snapshots (year, month, count, snapshotted_at) VALUES (?, ?, ?, ?)",
                    [(2026, 6, 837, now), (2026, 7, 663, now)],
                )
                self._needs_first_email = True

    def create_job(self, batch_id: str, name: str, model_image: Dict[str, str],
                   swatch_image: Dict[str, str], cad_design: Dict[str, str], instructions: str, quantity: int,
                   user_email: str, timeout_minutes: int = 4, instruction_id: int = None,
                   matrix_combinations: List[Dict] = None) -> Dict[str, Any]:
        """
        Create a new job record.

        Args:
            batch_id: Unique batch identifier (shared with database logs)
            name: Human-readable job name
            model_image: Dict with 'name', 'path', 'url'
            swatch_image: Dict with 'name', 'path', 'url'
            cad_design: Dict with 'name', 'path', 'url'
            instructions: Processing instructions
            quantity: Number of images to generate
            user_email: User who created the job
            timeout_minutes: Maximum time to wait for each image generation in minutes (default: 4)
            instruction_id: ID of the base instruction used (optional)
            matrix_combinations: List of matrix combinations for matrix batches

        Returns:
            Complete job record
        """
        now = datetime.now().isoformat()

        job_data = {
            'id': batch_id,
            'name': name,
            'status': 'pending',
            'created_at': now,
            'updated_at': now,
            'progress': 0,
            'user_email': user_email,
            'model': model_image,
            'swatch': swatch_image,
            'instructions': instructions,
            'instruction_id': instruction_id,
            'quantity': quantity,
            'timeout_minutes': timeout_minutes,
            'generated_images': [],
            'error_message': None,
            'matrix_combinations': matrix_combinations or []
        }

        with self._get_db() as conn:
            conn.execute("""
                INSERT INTO dashboard_jobs (
                    batch_id, name, status, created_at, updated_at, progress,
                    user_email, model_image_name, model_image_path, model_image_url,
                    swatch_image_name, swatch_image_path, swatch_image_url,
                    cad_design_name, cad_design_path, cad_design_url,
                    instructions, instruction_id, quantity, timeout_minutes, generated_images, error_message, matrix_combinations
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                batch_id, name, 'pending', now, now, 0,
                user_email, model_image['name'], model_image['path'], model_image['url'],
                swatch_image['name'], swatch_image['path'], swatch_image['url'],
                cad_design['name'], cad_design['path'], cad_design['url'],
                instructions, instruction_id, quantity, timeout_minutes, json.dumps([]), None, json.dumps(matrix_combinations or [])
            ))

        self._sync_job_to_history(batch_id)
        return job_data

    def _sync_job_to_history(self, batch_id: str) -> None:
        """Copy current dashboard_jobs row to permanent history (if history_storage set)."""
        if not self.history_storage:
            return
        with self._get_db() as conn:
            cursor = conn.execute("SELECT * FROM dashboard_jobs WHERE batch_id = ?", (batch_id,))
            row = cursor.fetchone()
            if row:
                self.history_storage.upsert_from_row(dict(row))

    def get_job(self, batch_id: str) -> Optional[Dict[str, Any]]:
        """Get a job by batch ID."""
        with self._get_db() as conn:
            cursor = conn.execute(
                "SELECT * FROM dashboard_jobs WHERE batch_id = ?",
                (batch_id,)
            )
            row = cursor.fetchone()

            if not row:
                return None

            return self._row_to_job_dict(row)

    def update_job(self, batch_id: str, **updates) -> bool:
        """
        Update job fields.

        Args:
            batch_id: Job identifier
            **updates: Fields to update (status, progress, generated_images, error_message, etc.)

        Returns:
            True if job was found and updated
        """
        if not updates:
            return False

        # Always update the updated_at timestamp
        updates['updated_at'] = datetime.now().isoformat()

        # Handle generated_images serialization
        if 'generated_images' in updates:
            updates['generated_images'] = json.dumps(updates['generated_images'])

        # Build dynamic update query
        set_clauses = []
        values = []
        for key, value in updates.items():
            if key == 'generated_images':
                set_clauses.append("generated_images = ?")
            elif key in ['status', 'progress', 'error_message', 'updated_at', 'quantity', 'timeout_minutes', 'queue_position', 'queued_at', 'started_at']:
                set_clauses.append(f"{key} = ?")
            values.append(value)

        if not set_clauses:
            return False

        values.append(batch_id)
        query = f"UPDATE dashboard_jobs SET {', '.join(set_clauses)} WHERE batch_id = ?"

        with self._get_db() as conn:
            cursor = conn.execute(query, values)
            updated = cursor.rowcount > 0
        if updated:
            self._sync_job_to_history(batch_id)
        return updated

    def get_recent_jobs(self, limit: int = 10, user_email: str = None) -> List[Dict[str, Any]]:
        """Get recent jobs, optionally filtered by user."""
        query = "SELECT * FROM dashboard_jobs"
        params = []

        if user_email:
            query += " WHERE user_email = ?"
            params.append(user_email)

        query += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)

        with self._get_db() as conn:
            cursor = conn.execute(query, params)
            rows = cursor.fetchall()
            return [self._row_to_job_dict(row) for row in rows]

    def get_all_jobs(self, user_email: str = None) -> List[Dict[str, Any]]:
        """Get all jobs, optionally filtered by user."""
        query = "SELECT * FROM dashboard_jobs"
        params = []

        if user_email:
            query += " WHERE user_email = ?"
            params.append(user_email)

        query += " ORDER BY created_at DESC"

        with self._get_db() as conn:
            cursor = conn.execute(query, params)
            rows = cursor.fetchall()
            return [self._row_to_job_dict(row) for row in rows]

    def get_stats(self, user_email: str = None) -> Dict[str, int]:
        """Get processing statistics."""
        now = datetime.now()
        today = now.date().isoformat()

        # Calculate week start (7 days ago)
        week_start = (now - timedelta(days=7)).isoformat()

        # Calendar month start (1st of current month at midnight)
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0).isoformat()

        # Last calendar month: first day of previous month → first day of current month
        if now.month == 1:
            last_month_start = now.replace(year=now.year - 1, month=12, day=1, hour=0, minute=0, second=0, microsecond=0).isoformat()
        else:
            last_month_start = now.replace(month=now.month - 1, day=1, hour=0, minute=0, second=0, microsecond=0).isoformat()
        last_month_end = month_start

        # Count actual generated images, not just completed batches
        query_base = """
            SELECT
                COALESCE(SUM(CASE WHEN DATE(created_at) = ? THEN json_array_length(generated_images) ELSE 0 END), 0) as today,
                COALESCE(SUM(CASE WHEN created_at >= ? THEN json_array_length(generated_images) ELSE 0 END), 0) as this_week,
                COALESCE(SUM(CASE WHEN created_at >= ? THEN json_array_length(generated_images) ELSE 0 END), 0) as this_month,
                COALESCE(SUM(CASE WHEN created_at >= ? AND created_at < ? THEN json_array_length(generated_images) ELSE 0 END), 0) as last_month
            FROM dashboard_jobs
            WHERE status = 'completed' AND generated_images IS NOT NULL
        """

        params = [today, week_start, month_start, last_month_start, last_month_end]

        if user_email:
            query_base += " AND user_email = ?"
            params.append(user_email)

        with self._get_db() as conn:
            cursor = conn.execute(query_base, params)
            row = cursor.fetchone()
            return {
                'today': row[0] or 0,
                'this_week': row[1] or 0,
                'this_month': row[2] or 0,
                'last_month': row[3] or 0
            }

    def get_monthly_image_counts(self, months: int = 14) -> List[Dict[str, Any]]:
        """
        Get image counts for the past N months plus current month.

        Args:
            months: Number of past months to include (default: 14)

        Returns:
            List of dicts with keys: year, month, count
            - year: int (e.g., 2025)
            - month: int (1-12, where 1=January, 12=December)
            - count: int (number of images generated)
            Example: [{"year": 2025, "month": 12, "count": 42}, {"year": 2025, "month": 11, "count": 0}, ...]

        Note:
            - Returns data for all months in the range, including months with zero counts
            - Months are returned in chronological order (oldest first)
            - The calling function should reverse this to display most recent first
        """
        from calendar import monthrange

        now = datetime.now()
        current_year = now.year
        current_month = now.month

        # Generate date range: past N months plus current month
        date_ranges = []
        for i in range(months + 1):  # +1 to include current month
            # Calculate month and year
            target_month = current_month - i
            target_year = current_year

            # Handle year rollover
            while target_month <= 0:
                target_month += 12
                target_year -= 1

            # Get first and last day of the month
            first_day = datetime(target_year, target_month, 1)
            last_day_num = monthrange(target_year, target_month)[1]
            last_day = datetime(target_year, target_month, last_day_num, 23, 59, 59)

            date_ranges.append({
                'year': target_year,
                'month': target_month,
                'start': first_day.isoformat(),
                'end': last_day.isoformat()
            })

        # Reverse to get chronological order (oldest first)
        date_ranges.reverse()

        # Query database for image counts grouped by year and month
        with self._get_db() as conn:
            # Build query to get counts for each month in range
            results = []
            for date_range in date_ranges:
                cursor = conn.execute("""
                    SELECT COALESCE(SUM(json_array_length(generated_images)), 0) as count
                    FROM dashboard_jobs
                    WHERE status = 'completed'
                    AND generated_images IS NOT NULL
                    AND created_at >= ?
                    AND created_at <= ?
                """, (date_range['start'], date_range['end']))

                row = cursor.fetchone()
                count = row[0] if row else 0

                results.append({
                    'year': date_range['year'],
                    'month': date_range['month'],
                    'count': int(count)
                })

        return results

    def snapshot_and_record_month(self, year: int, month: int) -> None:
        """
        Query dashboard_jobs for the given month's completed image count and upsert into
        monthly_usage_snapshots. Safe to call multiple times (ON CONFLICT UPDATE).

        Args:
            year: Calendar year (e.g. 2025)
            month: Calendar month (1–12)
        """
        from calendar import monthrange
        first_day = datetime(year, month, 1).isoformat()
        last_day = datetime(year, month, monthrange(year, month)[1], 23, 59, 59).isoformat()
        with self._get_db() as conn:
            row = conn.execute("""
                SELECT COALESCE(SUM(json_array_length(generated_images)), 0)
                FROM dashboard_jobs
                WHERE status = 'completed' AND generated_images IS NOT NULL
                AND created_at >= ? AND created_at <= ?
            """, (first_day, last_day)).fetchone()
            count = int(row[0]) if row and row[0] is not None else 0
            now = datetime.now().isoformat()
            conn.execute("""
                INSERT OR IGNORE INTO monthly_usage_snapshots (year, month, count, snapshotted_at)
                VALUES (?, ?, ?, ?)
            """, (year, month, count, now))

    def get_monthly_counts_for_email(self, months: int = 14) -> List[Dict[str, Any]]:
        """
        Return monthly image counts for the usage-stats email. Historical months (not the
        current in-progress month) are served from monthly_usage_snapshots so the data
        survives dashboard_jobs pruning. The current month is always queried live.

        Args:
            months: Number of past completed months to include (default: 14)

        Returns:
            List of dicts with keys: year, month, count — chronological order (oldest first).
        """
        from calendar import monthrange
        now = datetime.now()
        current_year, current_month = now.year, now.month
        month_specs = []
        for i in range(months + 1):
            m, y = current_month - i, current_year
            while m <= 0:
                m += 12
                y -= 1
            month_specs.append((y, m))
        month_specs.reverse()  # oldest first

        results = []
        with self._get_db() as conn:
            for target_year, target_month in month_specs:
                first_day = datetime(target_year, target_month, 1).isoformat()
                last_day = datetime(target_year, target_month, monthrange(target_year, target_month)[1], 23, 59, 59).isoformat()
                is_current = (target_year == current_year and target_month == current_month)
                count = None
                if not is_current:
                    snap = conn.execute(
                        "SELECT count FROM monthly_usage_snapshots WHERE year = ? AND month = ?",
                        (target_year, target_month)
                    ).fetchone()
                    if snap is not None:
                        count = int(snap[0])
                if count is None:
                    row = conn.execute("""
                        SELECT COALESCE(SUM(json_array_length(generated_images)), 0)
                        FROM dashboard_jobs
                        WHERE status = 'completed' AND generated_images IS NOT NULL
                        AND created_at >= ? AND created_at <= ?
                    """, (first_day, last_day)).fetchone()
                    count = int(row[0]) if row and row[0] is not None else 0
                results.append({'year': target_year, 'month': target_month, 'count': count})
        return results

    def was_monthly_email_sent(self, year: int, month: int) -> bool:
        """Return True if the scheduled usage email was already sent for this year/month."""
        with self._get_db() as conn:
            row = conn.execute(
                "SELECT email_sent_at FROM monthly_usage_snapshots WHERE year = ? AND month = ? AND email_sent_at IS NOT NULL",
                (year, month)
            ).fetchone()
        return row is not None

    def record_monthly_email_sent(self, year: int, month: int) -> None:
        """
        Mark year/month as emailed. Upserts so it works even if the snapshot row
        doesn't exist yet (e.g. a month with 0 images that was never explicitly snapshotted).
        """
        now = datetime.now().isoformat()
        with self._get_db() as conn:
            conn.execute("""
                INSERT INTO monthly_usage_snapshots (year, month, count, snapshotted_at, email_sent_at)
                VALUES (?, ?, 0, ?, ?)
                ON CONFLICT(year, month) DO UPDATE SET email_sent_at = excluded.email_sent_at
            """, (year, month, now, now))

    def count_user_images_today(self, user_email: str) -> int:
        """Count total images generated by a user today using optimized JSON aggregation."""
        now = datetime.now()
        today = now.date().isoformat()

        with self._get_db() as conn:
            cursor = conn.execute("""
                SELECT COALESCE(SUM(json_array_length(generated_images)), 0)
                FROM dashboard_jobs
                WHERE user_email = ? AND DATE(created_at) = ? AND status = 'completed'
                AND generated_images IS NOT NULL
            """, (user_email, today))
            result = cursor.fetchone()
            return result[0] if result and result[0] is not None else 0

    def count_user_total_images(self, user_email: str) -> int:
        """Count total images generated by a user across all time using optimized JSON aggregation."""
        with self._get_db() as conn:
            cursor = conn.execute("""
                SELECT COALESCE(SUM(json_array_length(generated_images)), 0)
                FROM dashboard_jobs
                WHERE user_email = ? AND status = 'completed'
                AND generated_images IS NOT NULL
            """, (user_email,))
            result = cursor.fetchone()
            return result[0] if result and result[0] is not None else 0

    def count_user_images_this_month(self, user_email: str) -> int:
        """Count images generated by a user since the 1st of the current calendar month."""
        now = datetime.now()
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0).isoformat()
        with self._get_db() as conn:
            cursor = conn.execute("""
                SELECT COALESCE(SUM(json_array_length(generated_images)), 0)
                FROM dashboard_jobs
                WHERE user_email = ? AND created_at >= ? AND status = 'completed'
                AND generated_images IS NOT NULL
            """, (user_email, month_start))
            result = cursor.fetchone()
            return result[0] if result and result[0] is not None else 0

    def create_batch_with_atomic_limits(
        self, user_email: str, batch_image_count: int, bypass_limits: bool = False, **batch_data
    ) -> str:
        """
        Create batch with atomic limit checking using database constraints.
        This prevents race conditions where multiple requests could exceed limits.
        Args:
            user_email: The user's email address.
            batch_image_count: Number of images to generate.
            bypass_limits: When True, skip the daily/monthly limit checks (used when user explicitly overrides).
            **batch_data: Additional batch fields forwarded to _create_batch_internal.
        """
        from src.config_apply import CONFIG

        with self._get_db() as conn:
            conn.execute("BEGIN EXCLUSIVE")  # Lock entire database
            try:
                if not bypass_limits:
                    # Get current counts within transaction
                    now = datetime.now()
                    today = now.date().isoformat()
                    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0).isoformat()

                    # Count today and this-calendar-month atomically
                    cursor = conn.execute("""
                        SELECT
                            COALESCE(SUM(CASE WHEN DATE(created_at) = ? THEN json_array_length(generated_images) ELSE 0 END), 0) as today_count,
                            COALESCE(SUM(CASE WHEN created_at >= ? THEN json_array_length(generated_images) ELSE 0 END), 0) as month_count
                        FROM dashboard_jobs
                        WHERE user_email = ? AND status = 'completed' AND generated_images IS NOT NULL
                    """, (today, month_start, user_email))

                    images_today, images_this_month = cursor.fetchone()

                    # Check limits within same transaction
                    if images_today + batch_image_count > CONFIG.MAX_IMAGES_PER_USER_PER_DAY:
                        raise ValueError(f"Would exceed daily limit: {images_today + batch_image_count} > {CONFIG.MAX_IMAGES_PER_USER_PER_DAY}")

                    if images_this_month + batch_image_count > CONFIG.MAX_TOTAL_IMAGES_PER_USER:
                        raise ValueError(f"Would exceed monthly limit: {images_this_month + batch_image_count} > {CONFIG.MAX_TOTAL_IMAGES_PER_USER}")

                # Create batch within same locked transaction
                batch_id = self._create_batch_internal(conn, user_email, **batch_data)

                conn.commit()  # Atomic: either both succeed or both fail
                self._sync_job_to_history(batch_id)
                return batch_id

            except Exception:
                conn.rollback()  # Ensure cleanup on any error
                raise

    def _create_batch_internal(self, conn, user_email: str, **batch_data) -> str:
        """Internal method to create batch within a transaction."""
        batch_id = batch_data.get('batch_id')
        name = batch_data.get('name')
        model_image = batch_data.get('model_image')
        swatch_image = batch_data.get('swatch_image')
        instructions = batch_data.get('instructions')
        quantity = batch_data.get('quantity')
        timeout_minutes = batch_data.get('timeout_minutes', 4)

        now = datetime.now().isoformat()

        conn.execute("""
            INSERT INTO dashboard_jobs (
                batch_id, name, status, created_at, updated_at, progress, user_email,
                model_image_name, model_image_path, model_image_url,
                swatch_image_name, swatch_image_path, swatch_image_url,
                cad_design_name, cad_design_path, cad_design_url,
                instructions, instruction_id, quantity, timeout_minutes, generated_images
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            batch_id, name, 'pending', now, now, 0, user_email,
            model_image['name'], model_image['path'], model_image['url'],
            swatch_image['name'], swatch_image['path'], swatch_image['url'],
            batch_data.get('cad_design', {}).get('name'),
            batch_data.get('cad_design', {}).get('path'),
            batch_data.get('cad_design', {}).get('url'),
            instructions, batch_data.get('instruction_id'), quantity, timeout_minutes, '[]'
        ))

        return batch_id

    def toggle_favorite(self, batch_id: str, image_id: str) -> bool:
        """Toggle favorite status of an image."""
        job = self.get_job(batch_id)
        if not job:
            return False

        generated_images = job['generated_images']
        for image in generated_images:
            if image['id'] == image_id:
                image['is_favorite'] = not image['is_favorite']
                return self.update_job(batch_id, generated_images=generated_images)

        return False

    def _normalize_generated_images(self, images: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Normalize generated images to ensure all required fields are present."""
        normalized = []
        for image in images:
            # Ensure is_favorite is always a boolean, defaulting to False
            if 'is_favorite' not in image or image.get('is_favorite') is None:
                image['is_favorite'] = False
            else:
                # Ensure it's a boolean (handle string "true"/"false" from JSON)
                is_fav = image.get('is_favorite')
                if isinstance(is_fav, str):
                    image['is_favorite'] = is_fav.lower() in ('true', '1', 'yes')
                else:
                    image['is_favorite'] = bool(is_fav)
            normalized.append(image)
        return normalized

    def _row_to_job_dict(self, row: sqlite3.Row) -> Dict[str, Any]:
        """Convert database row to job dictionary."""
        # Handle columns that might not exist in older databases
        timeout_minutes = 4  # Default value
        queue_position = None
        queued_at = None
        started_at = None

        try:
            timeout_minutes = row['timeout_minutes']
        except (KeyError, IndexError):
            pass

        try:
            queue_position = row['queue_position']
        except (KeyError, IndexError):
            pass

        try:
            queued_at = row['queued_at']
        except (KeyError, IndexError):
            pass

        try:
            started_at = row['started_at']
        except (KeyError, IndexError):
            pass

        return {
            'id': row['batch_id'],
            'name': row['name'],
            'status': row['status'],
            'created_at': row['created_at'],
            'updated_at': row['updated_at'],
            'progress': row['progress'],
            'user_email': row['user_email'],
            'model': {
                'name': row['model_image_name'],
                'path': row['model_image_path'],
                'url': row['model_image_url']
            },
            'swatch': {
                'name': row['swatch_image_name'],
                'path': row['swatch_image_path'],
                'url': row['swatch_image_url']
            },
            'cad_design': {
                'name': row['cad_design_name'],
                'path': row['cad_design_path'],
                'url': row['cad_design_url']
            },
            'instructions': row['instructions'],
            'instruction_id': row['instruction_id'] if 'instruction_id' in row.keys() else None,
            'quantity': row['quantity'],
            'timeout_minutes': timeout_minutes,
            'queue_position': queue_position,
            'queued_at': queued_at,
            'started_at': started_at,
            'generated_images': self._normalize_generated_images(json.loads(row['generated_images'] or '[]')),
            'error_message': row['error_message'],
            'matrix_combinations': json.loads(row['matrix_combinations'] or '[]') if 'matrix_combinations' in row.keys() else []
        }

    def get_next_queue_position(self) -> int:
        """Get the next available queue position."""
        with self._get_db() as conn:
            cursor = conn.execute("""
                SELECT COALESCE(MAX(queue_position), 0) + 1
                FROM dashboard_jobs
                WHERE status = 'queued'
            """)
            return cursor.fetchone()[0]

    def get_queued_jobs(self) -> List[Dict[str, Any]]:
        """Get all jobs currently in the queue, ordered by queue position."""
        with self._get_db() as conn:
            cursor = conn.execute("""
                SELECT * FROM dashboard_jobs
                WHERE status = 'queued'
                ORDER BY queue_position ASC
            """)
            rows = cursor.fetchall()
            return [self._row_to_job_dict(row) for row in rows]

    def get_running_jobs_count(self) -> int:
        """Get count of currently running jobs."""
        with self._get_db() as conn:
            cursor = conn.execute("""
                SELECT COUNT(*) FROM dashboard_jobs WHERE status = 'running'
            """)
            return cursor.fetchone()[0]

    def get_queue_stats(self) -> Dict[str, int]:
        """Get queue statistics."""
        with self._get_db() as conn:
            # Get counts by status
            cursor = conn.execute("""
                SELECT status, COUNT(*) as count
                FROM dashboard_jobs
                WHERE status IN ('queued', 'running')
                GROUP BY status
            """)

            stats = {'queued': 0, 'running': 0}
            for row in cursor.fetchall():
                stats[row[0]] = row[1]
            stats['total_in_progress'] = stats['queued'] + stats['running']
            return stats

    def check_image_limits(self, user_email: str) -> tuple[int, int]:
        """Check remaining image limits for a user.

        Uses the same counting logic as count_user_images_today / count_user_images_this_month:
        only completed batches, actual generated images (not requested quantity).

        Returns:
            tuple: (daily_remaining, monthly_remaining)
        """
        from src.config_apply import CONFIG

        now = datetime.now()
        today = now.date().isoformat()
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0).isoformat()

        with self._get_db() as conn:
            cursor = conn.execute(
                """
                SELECT
                    COALESCE(SUM(CASE WHEN DATE(created_at) = ? THEN json_array_length(generated_images) ELSE 0 END), 0),
                    COALESCE(SUM(CASE WHEN created_at >= ? THEN json_array_length(generated_images) ELSE 0 END), 0)
                FROM dashboard_jobs
                WHERE user_email = ? AND status = 'completed' AND generated_images IS NOT NULL
                """,
                (today, month_start, user_email),
            )
            daily_used, monthly_used = cursor.fetchone()

        daily_remaining = max(0, CONFIG.MAX_IMAGES_PER_USER_PER_DAY - daily_used)
        monthly_remaining = max(0, CONFIG.MAX_TOTAL_IMAGES_PER_USER - monthly_used)
        return daily_remaining, monthly_remaining
