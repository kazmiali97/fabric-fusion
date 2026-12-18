"""
Batch job history storage: permanent record of all batches (never pruned).
Uses DbJig like other app DBs; synced from dashboard_jobs on create/update.
"""

import json
import logging
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from totodev.dbjig import DbJig

from src.config_apply import CONFIG

# Columns for batch_job_history (must match schema). Writes use a fresh connection
# so upsert_from_row is safe when called from worker threads (DbJig.db() is thread-bound).
_HISTORY_COLS = [
    "batch_id", "name", "status", "created_at", "updated_at", "progress",
    "user_email",
    "model_image_name", "model_image_path", "model_image_url",
    "swatch_image_name", "swatch_image_path", "swatch_image_url",
    "cad_design_name", "cad_design_path", "cad_design_url",
    "instructions", "instruction_id", "quantity", "timeout_minutes",
    "generated_images", "error_message", "matrix_combinations",
    "queue_position", "queued_at", "started_at",
]


class BatchJobHistoryStorage:
    """Stores a permanent copy of every batch job. Not pruned by the purging service."""

    TABLE = "batch_job_history"

    def __init__(self):
        """Initialize the batch job history DB using DbJig."""
        self.logger = logging.getLogger(__name__)
        self.db_path = Path(CONFIG["DB_DIR"]) / "batch_job_history.sqlite3"
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        schema_dir = Path(__file__).parent.parent / "batch_job_history"
        self.dbjig = DbJig(
            db_file=str(self.db_path),
            loadsources=[str(schema_dir)],
        )
        try:
            self.dbjig.upgrade(None)
            self.logger.info("Batch job history database initialized at %s", self.db_path)
        except Exception as e:
            self.logger.error("Failed to initialize batch job history database: %s", e)
            raise

    def upsert_from_row(self, row: Dict[str, Any]) -> bool:
        """
        Insert or replace one batch job snapshot (same column names as dashboard_jobs).
        Called by DashboardJobStorage when a job is created or updated.
        Uses a fresh connection so this is safe from any thread (DbJig.db() is thread-bound).
        """
        if not row:
            return False
        data = {k: row.get(k) for k in _HISTORY_COLS if k in row}
        if "batch_id" not in data or data["batch_id"] is None:
            return False
        try:
            conn = sqlite3.connect(str(self.db_path), timeout=30.0)
            try:
                cols = [k for k in _HISTORY_COLS if k in data]
                placeholders = ", ".join("?" for _ in cols)
                col_list = ", ".join(cols)
                updates = ", ".join(f"{c}=excluded.{c}" for c in cols if c != "batch_id")
                sql = (
                    f"INSERT INTO {self.TABLE} ({col_list}) VALUES ({placeholders}) "
                    f"ON CONFLICT(batch_id) DO UPDATE SET {updates}"
                )
                conn.execute(sql, [data[k] for k in cols])
                conn.commit()
            finally:
                conn.close()
            return True
        except Exception as e:
            self.logger.warning("Batch job history upsert failed for %s: %s", data.get("batch_id"), e)
            return False

    def get_job(self, batch_id: str) -> Optional[Dict[str, Any]]:
        """Return one batch record from history, or None."""
        rows = self.dbjig.select(
            f"SELECT * FROM {self.TABLE} WHERE batch_id = :batch_id",
            {"batch_id": batch_id},
        )
        if not rows:
            return None
        return dict(rows[0]) if hasattr(rows[0], "keys") else None

    def get_all_batches(
        self,
        user_email: Optional[str] = None,
        limit: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """Return batch history, optionally filtered by user, newest first."""
        sql = f"SELECT * FROM {self.TABLE}"
        params: Dict[str, Any] = {}
        if user_email:
            sql += " WHERE user_email = :user_email"
            params["user_email"] = user_email
        sql += " ORDER BY created_at DESC"
        if limit is not None:
            sql += " LIMIT :limit"
            params["limit"] = limit
        rows = self.dbjig.select(sql, params)
        return [dict(r) if hasattr(r, "keys") else r for r in rows]

    def _row_to_job_dict(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Convert a batch_job_history row to the same job shape as dashboard (id, model, swatch, generated_images, etc.)."""
        raw_images = row.get("generated_images") or "[]"
        try:
            generated_images = json.loads(raw_images) if isinstance(raw_images, str) else raw_images
        except (TypeError, json.JSONDecodeError):
            generated_images = []
        normalized = []
        for img in generated_images:
            if "is_favorite" not in img or img.get("is_favorite") is None:
                img = {**img, "is_favorite": False}
            else:
                fav = img.get("is_favorite")
                img = {**img, "is_favorite": bool(fav) if not isinstance(fav, str) else fav.lower() in ("true", "1", "yes")}
            normalized.append(img)
        raw_matrix = row.get("matrix_combinations") or "[]"
        try:
            matrix_combinations = json.loads(raw_matrix) if isinstance(raw_matrix, str) else raw_matrix
        except (TypeError, json.JSONDecodeError):
            matrix_combinations = []
        return {
            "id": row.get("batch_id"),
            "name": row.get("name"),
            "status": row.get("status"),
            "created_at": row.get("created_at"),
            "updated_at": row.get("updated_at"),
            "progress": row.get("progress", 0),
            "user_email": row.get("user_email"),
            "model": {
                "name": row.get("model_image_name") or "",
                "path": row.get("model_image_path") or "",
                "url": row.get("model_image_url") or "",
            },
            "swatch": {
                "name": row.get("swatch_image_name") or "",
                "path": row.get("swatch_image_path") or "",
                "url": row.get("swatch_image_url") or "",
            },
            "cad_design": {
                "name": row.get("cad_design_name") or "",
                "path": row.get("cad_design_path") or "",
                "url": row.get("cad_design_url") or "",
            },
            "instructions": row.get("instructions"),
            "instruction_id": row.get("instruction_id"),
            "quantity": row.get("quantity", 0),
            "timeout_minutes": row.get("timeout_minutes", 4),
            "generated_images": normalized,
            "error_message": row.get("error_message"),
            "matrix_combinations": matrix_combinations,
            "queue_position": row.get("queue_position"),
            "queued_at": row.get("queued_at"),
            "started_at": row.get("started_at"),
        }

    def get_history_paginated(self, offset: int, limit: int) -> Tuple[List[Dict[str, Any]], int]:
        """
        Return a page of history jobs in template shape (model, swatch, generated_images, etc.)
        and total count. Uses a fresh connection so safe from any thread.
        """
        conn = sqlite3.connect(str(self.db_path), timeout=30.0)
        conn.row_factory = sqlite3.Row
        try:
            cursor = conn.execute(f"SELECT COUNT(*) FROM {self.TABLE}")
            total = cursor.fetchone()[0]
            cursor = conn.execute(
                f"SELECT * FROM {self.TABLE} ORDER BY created_at DESC LIMIT ? OFFSET ?",
                (limit, offset),
            )
            rows = cursor.fetchall()
            jobs = [self._row_to_job_dict(dict(r)) for r in rows]
            return jobs, total
        finally:
            conn.close()

    def get_all_history_jobs(self) -> List[Dict[str, Any]]:
        """Return all history jobs in template shape for CSV export. Uses a fresh connection."""
        conn = sqlite3.connect(str(self.db_path), timeout=30.0)
        conn.row_factory = sqlite3.Row
        try:
            cursor = conn.execute(f"SELECT * FROM {self.TABLE} ORDER BY created_at DESC")
            rows = cursor.fetchall()
            return [self._row_to_job_dict(dict(r)) for r in rows]
        finally:
            conn.close()
