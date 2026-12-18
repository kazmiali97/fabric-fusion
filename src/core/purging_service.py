"""
Purging service for automatically cleaning up old images and database entries.
"""

import os
import logging
import threading
import time
import sqlite3
from contextlib import closing
import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Tuple, Set, Optional

_LAST_PURGE_FILE = "purging_service_last_run.json"

try:
    from PIL import Image
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

from src.config_apply import CONFIG


class PurgingService:
    """Automatically purges old images and database entries based on configurable retention periods."""
    
    def __init__(self):
        """Initialize the purging service."""
        self.logger = logging.getLogger(__name__)
        self._running = False
        self._thread = None
        self._last_purge: Optional[datetime] = self._load_last_purge()
        
    def start(self):
        """Start the purging service in a background thread."""
        if self._running:
            return
            
        self._running = True
        self._thread = threading.Thread(target=self._purge_loop, daemon=True)
        self._thread.start()
        self.logger.info("Purging service started")
        
    def stop(self):
        """Stop the purging service."""
        self._running = False
        if self._thread:
            self._thread.join(timeout=5)
        self.logger.info("Purging service stopped")
        
    def _purge_loop(self):
        """Main purging loop: runs only on the 1st of each month."""
        while self._running:
            try:
                now = datetime.now()
                # Run only on the 1st of the month (and only once per month)
                is_first = now.day == getattr(CONFIG, "PURGE_RUN_DAY_OF_MONTH", 1)
                already_ran_this_month = (
                    self._last_purge is not None
                    and self._last_purge.year == now.year
                    and self._last_purge.month == now.month
                )
                if is_first and not already_ran_this_month:
                    self._purge_old_data()
                    self._last_purge = now
                    self._save_last_purge(now)
                    self.logger.info("Monthly purge completed (1st of month)")
                # Check again in 1 hour (so we don't miss the 1st)
                for _ in range(3600):
                    if not self._running:
                        break
                    time.sleep(1)
            except Exception as e:
                self.logger.error(f"Error in purging loop: {e}")
                time.sleep(3600)
    
    def purge_now(self):
        """Manually trigger a purge operation immediately."""
        self.logger.info("Manual purge triggered")
        try:
            self._purge_old_data()
            self._last_purge = datetime.now()
            self._save_last_purge(self._last_purge)
            return True
        except Exception as e:
            self.logger.error(f"Error in manual purge: {e}")
            return False
                
    def _last_purge_path(self) -> Path:
        return Path(CONFIG["PROJ_DIRS"]["db"]) / _LAST_PURGE_FILE

    def _load_last_purge(self) -> Optional[datetime]:
        """Read persisted last-purge timestamp from disk; returns None if absent or unreadable."""
        try:
            path = self._last_purge_path()
            if not path.exists():
                return None
            data = json.loads(path.read_text())
            return datetime.fromisoformat(data["last_purge"])
        except Exception as e:
            logging.getLogger(__name__).warning(f"Could not load last purge timestamp: {e}")
            return None

    def _save_last_purge(self, ts: datetime) -> None:
        """Persist last-purge timestamp to disk so restarts don't re-run on the same day."""
        try:
            path = self._last_purge_path()
            path.write_text(json.dumps({"last_purge": ts.isoformat()}))
        except Exception as e:
            logging.getLogger(__name__).warning(f"Could not save last purge timestamp: {e}")

    def _purge_old_data(self):
        """Purge only output images and their DB entries (1 month retention). Does not touch uploads, models, swatch_cad_combos, or tags."""
        if not CONFIG.ENABLE_PURGING_SERVICE:
            return

        retention_days = CONFIG.PURGE_RETENTION_DAYS
        cutoff_date = datetime.now() - timedelta(days=retention_days)

        self.logger.info(f"Starting monthly purge: output images and entries older than {cutoff_date}")

        # Only output folder (no upload folder)
        deleted_images, deleted_file_paths = self._purge_old_output_images(cutoff_date)

        # Delete DB entries that referenced deleted files
        deleted_db_entries_for_images = self._purge_db_entries_for_files(deleted_file_paths)

        # Purge old dashboard_jobs and image_logs by date
        deleted_db_entries_by_date = self._purge_old_db_entries(cutoff_date)

        total_db_deleted = deleted_db_entries_for_images + deleted_db_entries_by_date

        self.logger.info(
            f"Purge completed: {deleted_images} output images deleted, "
            f"{deleted_db_entries_for_images} DB entries for deleted files, "
            f"{deleted_db_entries_by_date} DB entries by date. Total DB: {total_db_deleted}"
        )
        
    def _purge_old_output_images(self, cutoff_date: datetime) -> Tuple[int, Set[str]]:
        """Delete old image files from output folder only (uploads are not purged).
        
        Returns:
            Tuple of (deleted_count, set of deleted file paths)
        """
        deleted_count = 0
        deleted_paths = set()
        output_path = Path(CONFIG["OUTPUT_FOLDER"])
        if output_path.exists():
            count, paths = self._delete_old_files_in_folder(output_path, cutoff_date)
            deleted_count += count
            deleted_paths.update(paths)
        return deleted_count, deleted_paths
        
    def _delete_old_files_in_folder(self, folder_path: Path, cutoff_date: datetime) -> Tuple[int, Set[str]]:
        """Delete files older than cutoff date in specified folder.
        
        Returns:
            Tuple of (deleted_count, set of deleted file paths)
        """
        deleted_count = 0
        deleted_paths = set()
        
        try:
            for file_path in folder_path.iterdir():
                if file_path.is_file():
                    try:
                        # Get file modification time
                        mtime = datetime.fromtimestamp(file_path.stat().st_mtime)
                        if mtime < cutoff_date:
                            # Store both absolute and relative paths for matching
                            abs_path = str(file_path.resolve())
                            rel_path = str(file_path)
                            file_path.unlink()
                            deleted_count += 1
                            deleted_paths.add(abs_path)
                            deleted_paths.add(rel_path)
                            # Also add just the filename for matching
                            deleted_paths.add(file_path.name)
                            self.logger.debug(f"Deleted old file: {file_path}")
                    except (OSError, ValueError) as e:
                        self.logger.warning(f"Could not delete {file_path}: {e}")
        except OSError as e:
            self.logger.error(f"Error accessing folder {folder_path}: {e}")
            
        return deleted_count, deleted_paths
        
    def _purge_old_db_entries(self, cutoff_date: datetime) -> int:
        """Delete old database entries from both databases."""
        deleted_count = 0
        
        # Purge from main database (SwatchLogger)
        try:
            from src.core.database import SwatchLogger
            logger = SwatchLogger()
            deleted_count += self._purge_swatch_logger(logger, cutoff_date)
        except Exception as e:
            self.logger.error(f"Error purging SwatchLogger: {e}")
            
        # Purge from dashboard storage
        try:
            from src.web.dashboard_storage import DashboardJobStorage
            dashboard_path = str(Path(CONFIG["LOG_DIR"]) / 'dashboard_jobs.sqlite')
            dashboard = DashboardJobStorage(dashboard_path)
            deleted_count += self._purge_dashboard_storage(dashboard, cutoff_date)
        except Exception as e:
            self.logger.error(f"Error purging DashboardJobStorage: {e}")
            
        return deleted_count
        
    def _purge_swatch_logger(self, logger: 'SwatchLogger', cutoff_date: datetime) -> int:
        """Purge old entries from SwatchLogger database."""
        try:
            with logger._get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "DELETE FROM image_logs WHERE exec_datetime < ?",
                    (cutoff_date.isoformat(),)
                )
                deleted_count = cursor.rowcount
                conn.commit()
                return deleted_count
        except Exception as e:
            self.logger.error(f"Error purging SwatchLogger: {e}")
            return 0
            
    def _purge_dashboard_storage(self, dashboard: 'DashboardJobStorage', cutoff_date: datetime) -> int:
        """Purge old entries from DashboardJobStorage database."""
        try:
            with closing(sqlite3.connect(dashboard.db_path)) as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "DELETE FROM dashboard_jobs WHERE created_at < ?",
                    (cutoff_date.isoformat(),)
                )
                deleted_count = cursor.rowcount
                conn.commit()
                return deleted_count
        except Exception as e:
            self.logger.error(f"Error purging DashboardJobStorage: {e}")
            return 0
    
    def _purge_db_entries_for_files(self, deleted_file_paths: Set[str]) -> int:
        """Delete database entries that reference deleted image files.
        
        Args:
            deleted_file_paths: Set of file paths that were deleted
            
        Returns:
            Number of database entries deleted
        """
        if not deleted_file_paths:
            return 0
            
        deleted_count = 0
        
        # Purge from SwatchLogger database
        try:
            from src.core.database import SwatchLogger
            logger = SwatchLogger()
            deleted_count += self._purge_swatch_logger_for_files(logger, deleted_file_paths)
        except Exception as e:
            self.logger.error(f"Error purging SwatchLogger for deleted files: {e}")
        
        # Purge from DashboardJobStorage database
        try:
            from src.web.dashboard_storage import DashboardJobStorage
            dashboard_path = str(Path(CONFIG["LOG_DIR"]) / 'dashboard_jobs.sqlite')
            dashboard = DashboardJobStorage(dashboard_path)
            deleted_count += self._purge_dashboard_storage_for_files(dashboard, deleted_file_paths)
        except Exception as e:
            self.logger.error(f"Error purging DashboardJobStorage for deleted files: {e}")
        
        return deleted_count
    
    def _purge_swatch_logger_for_files(self, logger: 'SwatchLogger', deleted_file_paths: Set[str]) -> int:
        """Delete SwatchLogger entries that reference deleted files."""
        try:
            with logger._get_db_connection() as conn:
                cursor = conn.cursor()
                
                # Build query to check if any image path matches deleted files
                # Check model_image, swatch_image, cad_design, and output_file columns
                placeholders = ','.join('?' * len(deleted_file_paths))
                query = f"""
                    DELETE FROM image_logs 
                    WHERE model_image IN ({placeholders})
                       OR swatch_image IN ({placeholders})
                       OR cad_design IN ({placeholders})
                       OR output_file IN ({placeholders})
                """
                # Repeat the paths for each column check
                params = list(deleted_file_paths) * 4
                
                cursor.execute(query, params)
                deleted_count = cursor.rowcount
                conn.commit()
                
                if deleted_count > 0:
                    self.logger.info(f"Deleted {deleted_count} SwatchLogger entries for deleted files")
                
                return deleted_count
        except Exception as e:
            self.logger.error(f"Error purging SwatchLogger for files: {e}")
            return 0
    
    def _purge_dashboard_storage_for_files(self, dashboard: 'DashboardJobStorage', deleted_file_paths: Set[str]) -> int:
        """Delete DashboardJobStorage entries that reference deleted files."""
        try:
            with closing(sqlite3.connect(dashboard.db_path)) as conn:
                cursor = conn.cursor()
                
                # First, get all jobs to check their generated_images
                cursor.execute("SELECT batch_id, model_image_path, swatch_image_path, cad_design_path, generated_images FROM dashboard_jobs")
                rows = cursor.fetchall()
                
                deleted_batch_ids = set()
                
                for row in rows:
                    batch_id, model_path, swatch_path, cad_path, generated_images_json = row
                    
                    # Check if any of the main image paths match deleted files
                    if (model_path in deleted_file_paths or 
                        swatch_path in deleted_file_paths or 
                        cad_path in deleted_file_paths):
                        deleted_batch_ids.add(batch_id)
                        continue
                    
                    # Check generated_images JSON array
                    if generated_images_json:
                        try:
                            generated_images = json.loads(generated_images_json)
                            for img in generated_images:
                                img_path = img.get('path', '')
                                if img_path in deleted_file_paths:
                                    deleted_batch_ids.add(batch_id)
                                    break
                        except (json.JSONDecodeError, TypeError) as e:
                            self.logger.warning(f"Error parsing generated_images for batch {batch_id}: {e}")
                
                # Delete matching entries
                if deleted_batch_ids:
                    placeholders = ','.join('?' * len(deleted_batch_ids))
                    delete_query = f"DELETE FROM dashboard_jobs WHERE batch_id IN ({placeholders})"
                    cursor.execute(delete_query, list(deleted_batch_ids))
                    deleted_count = cursor.rowcount
                    conn.commit()
                    
                    if deleted_count > 0:
                        self.logger.info(f"Deleted {deleted_count} DashboardJobStorage entries for deleted files")
                    
                    return deleted_count
                
                return 0
        except Exception as e:
            self.logger.error(f"Error purging DashboardJobStorage for files: {e}")
            return 0
    
    def _purge_orphaned_db_entries(self) -> int:
        """Delete database entries whose referenced image files no longer exist.
        
        Returns:
            Number of orphaned database entries deleted
        """
        deleted_count = 0
        
        # Purge orphaned entries from SwatchLogger database
        try:
            from src.core.database import SwatchLogger
            logger = SwatchLogger()
            deleted_count += self._purge_orphaned_swatch_logger(logger)
        except Exception as e:
            self.logger.error(f"Error purging orphaned SwatchLogger entries: {e}")
        
        # Purge orphaned entries from DashboardJobStorage database
        try:
            from src.web.dashboard_storage import DashboardJobStorage
            dashboard_path = str(Path(CONFIG["LOG_DIR"]) / 'dashboard_jobs.sqlite')
            dashboard = DashboardJobStorage(dashboard_path)
            deleted_count += self._purge_orphaned_dashboard_storage(dashboard)
        except Exception as e:
            self.logger.error(f"Error purging orphaned DashboardJobStorage entries: {e}")
        
        return deleted_count
    
    def _purge_orphaned_swatch_cad_combos(self) -> int:
        """Delete swatch_cad_combos entries whose image files don't exist.
        
        Returns:
            Number of orphaned swatch_cad_combos entries deleted
        """
        try:
            from src.web.swatch_cad_manager import SwatchCADManager
            manager = SwatchCADManager()
            
            with closing(sqlite3.connect(manager.db_path)) as conn:
                cursor = conn.cursor()
                
                # Get all combos
                cursor.execute("""
                    SELECT id, swatch_image_path, cad_image_path 
                    FROM swatch_cad_combos
                """)
                rows = cursor.fetchall()
                
                orphaned_ids = []
                
                for row in rows:
                    combo_id, swatch_path, cad_path = row
                    is_orphaned = False
                    reason = []
                    
                    # Check swatch image - this is REQUIRED, so if missing/corrupted, mark as orphaned
                    if swatch_path:
                        swatch_path_obj = Path(swatch_path)
                        swatch_file = None
                        
                        # First, try the exact path as stored
                        if swatch_path_obj.exists():
                            swatch_file = swatch_path_obj
                        # If absolute path doesn't exist, it's definitely missing
                        elif swatch_path_obj.is_absolute():
                            is_orphaned = True
                            reason.append(f"swatch file not found at absolute path: {swatch_path}")
                        else:
                            # For relative paths, try to find it using our search method
                            swatch_file = self._find_image_file(swatch_path)
                            if not swatch_file:
                                # File not found in any expected location
                                is_orphaned = True
                                reason.append(f"swatch file not found: {swatch_path}")
                        
                    else:
                        # No swatch path at all - this is invalid
                        is_orphaned = True
                        reason.append("no swatch path")
                    
                    # CAD image is optional - if path exists but file doesn't exist, that's fine
                    # We only mark as orphaned if swatch is missing
                    
                    if is_orphaned:
                        self.logger.info(f"Marking swatch_cad_combo {combo_id} as orphaned: {', '.join(reason)}")
                        orphaned_ids.append(combo_id)
                    else:
                        # Log successful validation for debugging
                        self.logger.debug(f"swatch_cad_combo {combo_id} is valid - swatch: {swatch_path}, cad: {cad_path}")
                
                # Delete orphaned entries
                if orphaned_ids:
                    placeholders = ','.join('?' * len(orphaned_ids))
                    delete_query = f"DELETE FROM swatch_cad_combos WHERE id IN ({placeholders})"
                    cursor.execute(delete_query, orphaned_ids)
                    deleted_count = cursor.rowcount
                    conn.commit()
                    
                    if deleted_count > 0:
                        self.logger.info(f"Deleted {deleted_count} orphaned swatch_cad_combos entries")
                    
                    return deleted_count
                
                return 0
        except Exception as e:
            self.logger.error(f"Error purging orphaned swatch_cad_combos entries: {e}")
            return 0
    
    def _purge_orphaned_tag_associations(self) -> int:
        """Remove tag associations for purged models/swatches and recalculate tag counts."""
        try:
            from src.web.tags_manager import TagsManager
            manager = TagsManager()
            return manager.purge_orphaned_associations_and_recalculate_counts()
        except Exception as e:
            self.logger.error(f"Error purging orphaned tag associations: {e}")
            return 0

    def _purge_orphaned_models(self) -> int:
        """Delete models entries whose image files don't exist.
        
        Returns:
            Number of orphaned models entries deleted
        """
        try:
            from src.web.models_manager import ModelsManager
            manager = ModelsManager()
            
            with closing(sqlite3.connect(manager.db_path)) as conn:
                cursor = conn.cursor()
                
                # Get all models
                cursor.execute("""
                    SELECT id, file_path 
                    FROM models
                """)
                rows = cursor.fetchall()
                
                orphaned_ids = []
                
                for row in rows:
                    model_id, file_path = row
                    is_orphaned = False
                    
                    # Check model image file
                    if file_path:
                        model_file = self._find_image_file(file_path)
                        if not model_file:
                            is_orphaned = True
                    
                    if is_orphaned:
                        orphaned_ids.append(model_id)
                
                # Delete orphaned entries
                if orphaned_ids:
                    placeholders = ','.join('?' * len(orphaned_ids))
                    delete_query = f"DELETE FROM models WHERE id IN ({placeholders})"
                    cursor.execute(delete_query, orphaned_ids)
                    deleted_count = cursor.rowcount
                    conn.commit()
                    
                    if deleted_count > 0:
                        self.logger.info(f"Deleted {deleted_count} orphaned models entries")
                    
                    return deleted_count
                
                return 0
        except Exception as e:
            self.logger.error(f"Error purging orphaned models entries: {e}")
            return 0
    
    def _is_image_corrupted(self, file_path: Optional[Path], is_cad_file: bool = False) -> bool:
        """Check if an image file is corrupted or invalid.
        
        Args:
            file_path: Path to the image file (can be None)
            is_cad_file: If True, treat as CAD file (PDF, SVG, etc.) which PIL can't validate
            
        Returns:
            True if image is corrupted or invalid, False otherwise
        """
        if not file_path or not file_path.exists():
            return True
        
        # Check if file is empty
        try:
            if file_path.stat().st_size == 0:
                return True
        except OSError:
            return True
        
        # For CAD files (PDF, SVG, AI, EPS), only check existence and size
        # PIL can't validate these formats, so we skip PIL validation
        if is_cad_file:
            file_ext = file_path.suffix.lower()
            cad_extensions = ['.pdf', '.svg', '.ai', '.eps']
            if file_ext in cad_extensions:
                # CAD file exists and is not empty - consider it valid
                return False
            # If CAD file has image extension, fall through to image validation
        
        # For image files, try to open and validate with PIL
        if PIL_AVAILABLE:
            try:
                with Image.open(file_path) as img:
                    # Verify the image can be loaded
                    img.verify()
                    # Check if image dimensions are valid
                    if img.size[0] == 0 or img.size[1] == 0:
                        return True
                    # Try to load the image data (verify only checks structure)
                    img.load()
            except Exception as e:
                # If it's a CAD file with image extension, don't mark as corrupted
                # (might be a valid CAD file that PIL can't read)
                if is_cad_file:
                    self.logger.debug(f"CAD file {file_path} cannot be validated with PIL (may be valid): {e}")
                    return False
                self.logger.debug(f"Image {file_path} is corrupted: {e}")
                return True
        
        return False
    
    def _find_image_file(self, image_path: str) -> Optional[Path]:
        """Find image file by trying multiple path variations.
        
        Args:
            image_path: Path from database (could be absolute or relative)
            
        Returns:
            Path object if found, None otherwise
        """
        if not image_path:
            return None
        
        path = Path(image_path)
        
        # If path is absolute, only check that exact path
        if path.is_absolute():
            if path.exists():
                return path
            return None
        
        # For relative paths, try multiple locations
        # Try the path as-is (relative to current directory)
        if path.exists():
            return path.resolve()
        
        # Try relative to upload folder (most common location)
        upload_path = Path(CONFIG["UPLOAD_FOLDER"]) / path
        if upload_path.exists():
            return upload_path.resolve()
        
        # Try relative to output folder
        output_path = Path(CONFIG["OUTPUT_FOLDER"]) / path
        if output_path.exists():
            return output_path.resolve()
        
        # Try just the filename in upload folder
        upload_filename = Path(CONFIG["UPLOAD_FOLDER"]) / path.name
        if upload_filename.exists():
            return upload_filename.resolve()
        
        # Try just the filename in output folder
        output_filename = Path(CONFIG["OUTPUT_FOLDER"]) / path.name
        if output_filename.exists():
            return output_filename.resolve()
        
        return None
    
    def _purge_orphaned_swatch_logger(self, logger: 'SwatchLogger') -> int:
        """Delete SwatchLogger entries whose image files don't exist."""
        try:
            with logger._get_db_connection() as conn:
                cursor = conn.cursor()
                
                # Get all entries
                cursor.execute("SELECT id, model_image, swatch_image, cad_design, output_file FROM image_logs")
                rows = cursor.fetchall()
                
                orphaned_ids = []
                for row in rows:
                    entry_id, model_image, swatch_image, cad_design, output_file = row
                    is_orphaned = False
                    
                    # Check if output_file exists (main result file)
                    if output_file:
                        output_path = self._find_image_file(output_file)
                        if not output_path:
                            is_orphaned = True
                    
                    # Also check input files if they're in our managed folders
                    if not is_orphaned and model_image:
                        model_path = self._find_image_file(model_image)
                        if not model_path and str(model_image).startswith(str(CONFIG["UPLOAD_FOLDER"])):
                            # File doesn't exist and was supposed to be in upload folder
                            is_orphaned = True
                    
                    if not is_orphaned and swatch_image:
                        swatch_path = self._find_image_file(swatch_image)
                        if not swatch_path and str(swatch_image).startswith(str(CONFIG["UPLOAD_FOLDER"])):
                            # File doesn't exist and was supposed to be in upload folder
                            is_orphaned = True
                    
                    if is_orphaned:
                        orphaned_ids.append(entry_id)
                
                # Delete orphaned entries
                if orphaned_ids:
                    placeholders = ','.join('?' * len(orphaned_ids))
                    delete_query = f"DELETE FROM image_logs WHERE id IN ({placeholders})"
                    cursor.execute(delete_query, orphaned_ids)
                    deleted_count = cursor.rowcount
                    conn.commit()
                    
                    if deleted_count > 0:
                        self.logger.info(f"Deleted {deleted_count} orphaned SwatchLogger entries")
                    
                    return deleted_count
                
                return 0
        except Exception as e:
            self.logger.error(f"Error purging orphaned SwatchLogger entries: {e}")
            return 0
    
    def _purge_orphaned_dashboard_storage(self, dashboard: 'DashboardJobStorage') -> int:
        """Delete DashboardJobStorage entries whose image files don't exist."""
        try:
            with closing(sqlite3.connect(dashboard.db_path)) as conn:
                cursor = conn.cursor()
                
                # Get all jobs
                cursor.execute("""
                    SELECT batch_id, model_image_path, swatch_image_path, cad_design_path, generated_images 
                    FROM dashboard_jobs
                """)
                rows = cursor.fetchall()
                
                orphaned_batch_ids = []
                
                for row in rows:
                    batch_id, model_path, swatch_path, cad_path, generated_images_json = row
                    is_orphaned = False
                    
                    # Check main image paths - only check if files exist, not if they're corrupted
                    if model_path:
                        model_file = self._find_image_file(model_path)
                        if not model_file and str(model_path).startswith(str(CONFIG["UPLOAD_FOLDER"])):
                            # File doesn't exist and was supposed to be in upload folder
                            is_orphaned = True
                    
                    if not is_orphaned and swatch_path:
                        swatch_file = self._find_image_file(swatch_path)
                        if not swatch_file and str(swatch_path).startswith(str(CONFIG["UPLOAD_FOLDER"])):
                            # File doesn't exist and was supposed to be in upload folder
                            is_orphaned = True
                    
                    if not is_orphaned and cad_path:
                        cad_file = self._find_image_file(cad_path)
                        if not cad_file and str(cad_path).startswith(str(CONFIG["UPLOAD_FOLDER"])):
                            # File doesn't exist and was supposed to be in upload folder
                            is_orphaned = True
                    
                    # Check generated_images - only check if files exist
                    if not is_orphaned and generated_images_json:
                        try:
                            generated_images = json.loads(generated_images_json)
                            if generated_images:
                                # Check if all generated images are missing
                                all_missing = True
                                for img in generated_images:
                                    img_path = img.get('path', '')
                                    if img_path:
                                        img_file = self._find_image_file(img_path)
                                        if img_file:
                                            # Found at least one existing image
                                            all_missing = False
                                            break
                                
                                # Only mark as orphaned if ALL generated images are missing
                                # and there were supposed to be images
                                if all_missing and len(generated_images) > 0:
                                    is_orphaned = True
                        except (json.JSONDecodeError, TypeError) as e:
                            self.logger.warning(f"Error parsing generated_images for batch {batch_id}: {e}")
                            # If we can't parse the JSON, consider it orphaned
                            is_orphaned = True
                    
                    if is_orphaned:
                        orphaned_batch_ids.append(batch_id)
                
                # Delete orphaned entries
                if orphaned_batch_ids:
                    placeholders = ','.join('?' * len(orphaned_batch_ids))
                    delete_query = f"DELETE FROM dashboard_jobs WHERE batch_id IN ({placeholders})"
                    cursor.execute(delete_query, orphaned_batch_ids)
                    deleted_count = cursor.rowcount
                    conn.commit()
                    
                    if deleted_count > 0:
                        self.logger.info(f"Deleted {deleted_count} orphaned DashboardJobStorage entries")
                    
                    return deleted_count
                
                return 0
        except Exception as e:
            self.logger.error(f"Error purging orphaned DashboardJobStorage entries: {e}")
            return 0
            
    def get_status(self) -> dict:
        """Get the current status of the purging service."""
        return {
            'running': self._running,
            'last_purge': self._last_purge.isoformat() if self._last_purge else None,
            'enabled': CONFIG.ENABLE_PURGING_SERVICE,
            'run_day_of_month': getattr(CONFIG, 'PURGE_RUN_DAY_OF_MONTH', 1),
            'retention_days': CONFIG.PURGE_RETENTION_DAYS
        }
