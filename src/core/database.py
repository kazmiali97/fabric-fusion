"""
Database logging functionality for tracking image processing operations.
"""

import sqlite3
import time
import datetime
import queue
import os
from typing import Any, Dict, List
from pathlib import Path
from contextlib import contextmanager

from src.config_apply import CONFIG


class SwatchLogger:
    """Database logger for tracking image processing operations with concurrency support."""
    
    def __init__(self, db_path: str = None, max_retries: int = 3, busy_timeout: int = 30000, pool_size: int = 1):
        """
        Initialize the SwatchLogger with database connection pooling.
        
        Args:
            db_path: Path to the SQLite database file. If None, uses LOG_DIR environment variable.
            max_retries: Maximum number of retry attempts for database operations
            busy_timeout: Timeout in milliseconds for busy database operations
            pool_size: Number of database connections to maintain in the pool.
                     Default is 1 since this is currently a command-line program.
                     If converted to a server with concurrent access, increase this value.
        
        Note:
            The default pool_size of 1 is appropriate for single-threaded command-line usage.
            The connection pool provides basic connection reuse for efficiency.
        """
        if db_path is None:
            # Get log directory from config
            log_dir = CONFIG["LOG_DIR"]
            # Ensure the log directory exists
            Path(log_dir).mkdir(parents=True, exist_ok=True)
            # Build the full path using Path for cross-platform compatibility
            self.db_path = Path(log_dir) / 'fabric_fusion_server_logs.sqlite'
        else:
            self.db_path = Path(db_path)
            
        self.max_retries = max_retries
        self.busy_timeout = busy_timeout
        self.pool_size = pool_size
        self._connection_pool = queue.Queue(maxsize=pool_size)  # Pool of connections
        self._initialize_pool()
        self._ensure_table()

    def _get_connection(self) -> sqlite3.Connection:
        """Get a connection from the pool or create a new one."""
        try:
            return self._connection_pool.get_nowait()
        except queue.Empty:
            return self._create_connection()

    def _return_connection(self, conn: sqlite3.Connection):
        """Return a connection to the pool."""
        try:
            self._connection_pool.put_nowait(conn)
        except queue.Full:
            conn.close()

    def _create_connection(self) -> sqlite3.Connection:
        """Create a new SQLite connection with proper settings for concurrency."""
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        
        # Set PRAGMA settings for better concurrency
        conn.execute("PRAGMA journal_mode=WAL")  # Write-Ahead Logging for better concurrency
        conn.execute("PRAGMA synchronous=NORMAL")  # Balance between safety and performance
        conn.execute("PRAGMA cache_size=10000")  # Increase cache size
        conn.execute("PRAGMA temp_store=MEMORY")  # Store temp tables in memory
        conn.execute("PRAGMA mmap_size=268435456")  # 256MB memory mapping
        conn.execute("PRAGMA busy_timeout=30000")  # 30 second timeout for busy database
        conn.execute("PRAGMA foreign_keys=ON")  # Enable foreign key constraints
        
        return conn

    def _initialize_pool(self):
        """Initialize the connection pool."""
        for _ in range(self.pool_size):
            conn = self._create_connection()
            self._connection_pool.put(conn)

    def _ensure_table(self):
        """Create the logging table if it doesn't exist."""
        with self._get_db_connection() as conn:
            cur = conn.cursor()
            cur.execute('''
                CREATE TABLE IF NOT EXISTS image_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    batch_id TEXT,
                    model_image TEXT,
                    swatch_image TEXT,
                    cad_design TEXT,
                    output_file TEXT,
                    exec_datetime TEXT,
                    succeeded INTEGER,
                    error_message TEXT,
                    log_message TEXT,
                    batch_start_time TEXT,
                    duration_seconds REAL,
                    critique_score REAL
                )
            ''')
            conn.commit()

    @contextmanager
    def _get_db_connection(self):
        """Context manager for database connections with retry logic."""
        conn = None
        try:
            for attempt in range(self.max_retries):
                try:
                    conn = self._get_connection()
                    yield conn
                    break
                except sqlite3.OperationalError as e:
                    if "database is locked" in str(e) or "database is busy" in str(e):
                        if attempt < self.max_retries - 1:
                            time.sleep(0.1 * (2 ** attempt))  # Exponential backoff
                            continue
                        else:
                            raise
                    else:
                        raise
                except Exception:
                    if conn:
                        conn.close()
                    raise
        finally:
            if conn:
                self._return_connection(conn)

    def log_image_attempt(self, log_row: Dict[str, Any]) -> None:
        """Log an image processing attempt to the database with retry logic."""
        with self._get_db_connection() as conn:
            keys = ','.join(log_row.keys())
            qmarks = ','.join('?' for _ in log_row)
            values = tuple(log_row.values())
            cur = conn.cursor()
            cur.execute(
                f'INSERT INTO image_logs ({keys}) VALUES ({qmarks})',
                values
            )
            conn.commit()

    def fetch_logs(self, begin_date: str, end_date: str) -> List[Dict[str, Any]]:
        """Fetch logs between the specified dates with retry logic."""
        with self._get_db_connection() as conn:
            cur = conn.cursor()
            cur.execute(
                '''
                SELECT batch_id, model_image, swatch_image, cad_design, output_file, exec_datetime,
                       succeeded, error_message, log_message, batch_start_time, critique_score
                FROM image_logs
                WHERE date(exec_datetime) >= date(?) AND date(exec_datetime) <= date(?)
                ORDER BY exec_datetime
                ''',
                (begin_date, end_date)
            )
            col_names = [desc[0] for desc in cur.description]
            return [dict(zip(col_names, row)) for row in cur.fetchall()]

    def fetch_recent_timings(self, limit: int = 100) -> List[float]:
        """Fetch recent successful image durations for prediction with retry logic."""
        with self._get_db_connection() as conn:
            cur = conn.cursor()
            cur.execute(
                '''
                SELECT CAST(strftime('%s', exec_datetime) AS FLOAT) - 
                       CAST(strftime('%s', batch_start_time) AS FLOAT) AS seconds
                FROM image_logs
                WHERE succeeded = 1
                ORDER BY exec_datetime DESC
                LIMIT ?
                ''',
                (limit,)
            )
            return [row[0] for row in cur.fetchall() if row[0] is not None]

    def close(self):
        """Close all database connections in the pool."""
        while not self._connection_pool.empty():
            try:
                conn = self._connection_pool.get_nowait()
                conn.close()
            except queue.Empty:
                break 