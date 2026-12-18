"""
Swatch CAD management system for the Fabric Fusion web application.
Handles CRUD operations for swatch and CAD image combos.
"""

import sqlite3
from contextlib import contextmanager
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional, List
from totodev.dbjig import DbJig
from totodev.logger import MyLogger

from src.config_apply import CONFIG

# Initialize logger
logger = MyLogger.shared_logger()


class SwatchCADCombo:
    """SwatchCADCombo class for the swatch CAD system."""
    
    def __init__(self, id: int = None, name: str = "", swatch_image_path: str = "", 
                 swatch_image_url: str = "", cad_image_path: str = "", cad_image_url: str = "",
                 swatch_file_size: int = None, cad_file_size: int = None,
                 swatch_mime_type: str = "", cad_mime_type: str = "",
                 created_at: str = None, updated_at: str = None, is_active: bool = True):
        self.id = id
        self.name = name.strip()
        self.swatch_image_path = swatch_image_path
        self.swatch_image_url = swatch_image_url
        self.cad_image_path = cad_image_path
        self.cad_image_url = cad_image_url
        self.swatch_file_size = swatch_file_size
        self.cad_file_size = cad_file_size
        self.swatch_mime_type = swatch_mime_type
        self.cad_mime_type = cad_mime_type
        self.created_at = created_at or datetime.utcnow().isoformat()
        self.updated_at = updated_at or datetime.utcnow().isoformat()
        self.is_active = is_active
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert swatch CAD combo to dictionary."""
        return {
            'id': self.id,
            'name': self.name,
            'swatch_image_path': self.swatch_image_path,
            'swatch_image_url': self.swatch_image_url,
            'cad_image_path': self.cad_image_path,
            'cad_image_url': self.cad_image_url,
            'swatch_file_size': self.swatch_file_size,
            'cad_file_size': self.cad_file_size,
            'swatch_mime_type': self.swatch_mime_type,
            'cad_mime_type': self.cad_mime_type,
            'created_at': self.created_at,
            'updated_at': self.updated_at,
            'is_active': self.is_active
        }
    
    @classmethod
    def from_db_row(cls, row: sqlite3.Row) -> 'SwatchCADCombo':
        """Create swatch CAD combo from database row."""
        return cls(
            id=row['id'],
            name=row['name'],
            swatch_image_path=row['swatch_image_path'],
            swatch_image_url=row['swatch_image_url'],
            cad_image_path=row['cad_image_path'],
            cad_image_url=row['cad_image_url'],
            swatch_file_size=row['swatch_file_size'],
            cad_file_size=row['cad_file_size'],
            swatch_mime_type=row['swatch_mime_type'],
            cad_mime_type=row['cad_mime_type'],
            created_at=row['created_at'],
            updated_at=row['updated_at'],
            is_active=bool(row['is_active'])
        )


class SwatchCADManager:
    """Manages swatch CAD combos in the database."""
    
    def __init__(self):
        """Initialize swatch CAD manager."""
        self.config = CONFIG
        self.db_path = Path(self.config["DB_DIR"]) / 'image_processing.sqlite3'
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Initialize database using dbjig
        self.dbjig = DbJig(
            db_file=str(self.db_path),
            loadsources=[str(Path(__file__).parent.parent / 'image_processing')]
        )
        logger.info(f"Initializing swatch CAD database at: {self.db_path}")
        
        try:
            self.dbjig.upgrade(None)
            logger.info("✅ Swatch CAD database initialized successfully")
        except Exception as e:
            logger.error(f"❌ Failed to initialize swatch CAD database: {e}")
            raise
    
    @contextmanager
    def _get_db(self):
        """Context manager yielding a database connection that commits on success and always closes."""
        conn = sqlite3.connect(self.db_path, timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
    
    def create_combo(self, name: str, swatch_image_path: str, swatch_image_url: str,
                    cad_image_path: str = None, cad_image_url: str = None,
                    swatch_file_size: int = None, cad_file_size: int = None,
                    swatch_mime_type: str = None, cad_mime_type: str = None) -> Optional[SwatchCADCombo]:
        """Create a new swatch CAD combo."""
        name = name.strip()
        
        if not name or not swatch_image_path or not swatch_image_url:
            logger.warning(f"Missing required fields: name={bool(name)}, swatch_image_path={bool(swatch_image_path)}, swatch_image_url={bool(swatch_image_url)}")
            return None
        
        # Validate URL format - should start with / or http:// or https://
        if swatch_image_url and not (swatch_image_url.startswith('/') or swatch_image_url.startswith('http://') or swatch_image_url.startswith('https://')):
            logger.error(f"Invalid swatch_image_url format: {swatch_image_url}")
            raise ValueError(f"Invalid swatch_image_url format. URL must start with '/', 'http://', or 'https://'. Got: {swatch_image_url[:50]}...")
        
        if cad_image_url and not (cad_image_url.startswith('/') or cad_image_url.startswith('http://') or cad_image_url.startswith('https://')):
            logger.error(f"Invalid cad_image_url format: {cad_image_url}")
            raise ValueError(f"Invalid cad_image_url format. URL must start with '/', 'http://', or 'https://'. Got: {cad_image_url[:50]}...")
        
        # Construct full file paths if only filenames are provided
        if not os.path.isabs(swatch_image_path):
            upload_folder = Path(self.config["UPLOAD_FOLDER"])
            full_swatch_path = str(upload_folder / swatch_image_path)
        else:
            full_swatch_path = swatch_image_path
            
        full_cad_path = None
        if cad_image_path:
            if not os.path.isabs(cad_image_path):
                upload_folder = Path(self.config["UPLOAD_FOLDER"])
                full_cad_path = str(upload_folder / cad_image_path)
            else:
                full_cad_path = cad_image_path
        
        try:
            with self._get_db() as conn:
                cursor = conn.cursor()
                
                now = datetime.utcnow().isoformat()
                
                # Log the values being inserted for debugging
                logger.debug(f"Inserting combo: name='{name}', swatch_url='{swatch_image_url}', cad_url='{cad_image_url}'")
                
                cursor.execute("""
                    INSERT INTO swatch_cad_combos 
                    (name, swatch_image_path, swatch_image_url, cad_image_path, cad_image_url,
                     swatch_file_size, cad_file_size, swatch_mime_type, cad_mime_type, 
                     created_at, updated_at, is_active)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (name, full_swatch_path, swatch_image_url, full_cad_path, cad_image_url,
                      swatch_file_size, cad_file_size, swatch_mime_type, cad_mime_type,
                      now, now, True))
                
                combo_id = cursor.lastrowid
                conn.commit()
                
                # Return the created combo
                cursor.execute("SELECT * FROM swatch_cad_combos WHERE id = ?", (combo_id,))
                row = cursor.fetchone()
                return SwatchCADCombo.from_db_row(row) if row else None
                
        except sqlite3.IntegrityError as e:
            logger.error(f"Database integrity error creating swatch CAD combo '{name}': {e}")
            logger.error(f"Values: name='{name}', swatch_url='{swatch_image_url}', cad_url='{cad_image_url}'")
            raise ValueError(f"Database constraint violation: {str(e)}")
        except ValueError as e:
            # Re-raise ValueError (from URL validation above)
            raise
        except Exception as e:
            error_msg = str(e)
            logger.error(f"Error creating swatch CAD combo '{name}': {error_msg}", exc_info=True)
            logger.error(f"Values: name='{name}', swatch_path='{swatch_image_path}', swatch_url='{swatch_image_url}', cad_path='{cad_image_path}', cad_url='{cad_image_url}'")
            # Check if this is the pattern matching error
            if "did not match" in error_msg.lower() or "pattern" in error_msg.lower():
                raise ValueError(f"Invalid input format: {error_msg}. Please check that URLs and filenames are valid.")
            raise ValueError(f"Failed to create combo: {error_msg}")
    
    def get_combo(self, combo_id: int) -> Optional[SwatchCADCombo]:
        """Get a swatch CAD combo by ID."""
        try:
            with self._get_db() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT * FROM swatch_cad_combos WHERE id = ?", (combo_id,))
                row = cursor.fetchone()
                return SwatchCADCombo.from_db_row(row) if row else None
        except Exception as e:
            logger.error(f"Error getting swatch CAD combo {combo_id}: {e}")
            return None
    
    def get_all_combos(self, active_only: bool = True, page: int = 1, per_page: int = 12) -> Dict[str, Any]:
        """Get all swatch CAD combos with pagination."""
        try:
            with self._get_db() as conn:
                cursor = conn.cursor()
                
                # Build base query
                base_query = "FROM swatch_cad_combos"
                where_clause = "WHERE is_active = 1" if active_only else ""
                
                # Get total count
                count_query = f"SELECT COUNT(*) {base_query} {where_clause}"
                cursor.execute(count_query)
                total_count = cursor.fetchone()[0]
                
                # Calculate pagination
                offset = (page - 1) * per_page
                total_pages = (total_count + per_page - 1) // per_page
                
                # Get paginated results
                query = f"""
                    SELECT * {base_query} 
                    {where_clause} 
                    ORDER BY created_at DESC 
                    LIMIT ? OFFSET ?
                """
                cursor.execute(query, (per_page, offset))
                rows = cursor.fetchall()
                
                combos = [SwatchCADCombo.from_db_row(row) for row in rows]
                
                return {
                    'combos': combos,
                    'pagination': {
                        'page': page,
                        'per_page': per_page,
                        'total_count': total_count,
                        'total_pages': total_pages,
                        'has_prev': page > 1,
                        'has_next': page < total_pages
                    }
                }
        except Exception as e:
            logger.error(f"Error getting paginated swatch CAD combos: {e}")
            return {
                'combos': [],
                'pagination': {
                    'page': 1,
                    'per_page': per_page,
                    'total_count': 0,
                    'total_pages': 0,
                    'has_prev': False,
                    'has_next': False
                }
            }
    
    def update_combo(self, combo_id: int, name: str = None, 
                    is_active: bool = None) -> Optional[SwatchCADCombo]:
        """Update a swatch CAD combo."""
        try:
            with self._get_db() as conn:
                cursor = conn.cursor()
                
                # Build update query dynamically
                updates = []
                params = []
                
                if name is not None:
                    updates.append("name = ?")
                    params.append(name.strip())
                
                if is_active is not None:
                    updates.append("is_active = ?")
                    params.append(is_active)
                
                if not updates:
                    return self.get_combo(combo_id)
                
                updates.append("updated_at = ?")
                params.append(datetime.utcnow().isoformat())
                params.append(combo_id)
                
                cursor.execute(f"""
                    UPDATE swatch_cad_combos 
                    SET {', '.join(updates)}
                    WHERE id = ?
                """, params)
                
                conn.commit()
                return self.get_combo(combo_id)
                
        except Exception as e:
            logger.error(f"Error updating swatch CAD combo {combo_id}: {e}")
            return None
    
    def delete_combo(self, combo_id: int) -> bool:
        """Delete a swatch CAD combo (soft delete by setting is_active to False)."""
        try:
            with self._get_db() as conn:
                cursor = conn.cursor()
                
                # Soft delete by setting is_active to False
                cursor.execute("""
                    UPDATE swatch_cad_combos 
                    SET is_active = 0, updated_at = ?
                    WHERE id = ?
                """, (datetime.utcnow().isoformat(), combo_id))
                
                conn.commit()
                return cursor.rowcount > 0
                
        except Exception as e:
            logger.error(f"Error deleting swatch CAD combo {combo_id}: {e}")
            return False
    
    def hard_delete_combo(self, combo_id: int) -> bool:
        """Permanently delete a swatch CAD combo from the database."""
        try:
            with self._get_db() as conn:
                cursor = conn.cursor()
                
                # Get combo info before deletion for file cleanup
                combo = self.get_combo(combo_id)
                if not combo:
                    return False
                
                # Delete from database
                cursor.execute("DELETE FROM swatch_cad_combos WHERE id = ?", (combo_id,))
                
                conn.commit()
                
                # Clean up files if they exist
                for file_path in [combo.swatch_image_path, combo.cad_image_path]:
                    if file_path and os.path.exists(file_path):
                        try:
                            os.remove(file_path)
                            logger.info(f"Deleted file: {file_path}")
                        except Exception as e:
                            logger.warning(f"Could not delete file {file_path}: {e}")
                
                return True
                
        except Exception as e:
            logger.error(f"Error hard deleting swatch CAD combo {combo_id}: {e}")
            return False
    
    def search_combos(self, query: str) -> List[SwatchCADCombo]:
        """Search swatch CAD combos by name."""
        try:
            with self._get_db() as conn:
                cursor = conn.cursor()
                
                search_term = f"%{query.strip()}%"
                cursor.execute("""
                    SELECT * FROM swatch_cad_combos 
                    WHERE name LIKE ? AND is_active = 1
                    ORDER BY name ASC
                """, (search_term,))
                
                rows = cursor.fetchall()
                return [SwatchCADCombo.from_db_row(row) for row in rows]
                
        except Exception as e:
            logger.error(f"Error searching swatch CAD combos: {e}")
            return []
    
    def get_combo_count(self) -> int:
        """Get the total count of active combos."""
        try:
            with self._get_db() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT COUNT(*) FROM swatch_cad_combos WHERE is_active = 1")
                return cursor.fetchone()[0]
        except Exception as e:
            logger.error(f"Error getting combo count: {e}")
            return 0
    
    def get_combos_by_tag(self, tag_name: str) -> List[SwatchCADCombo]:
        """Get combos that have a specific tag."""
        try:
            with self._get_db() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT sc.* FROM swatch_cad_combos sc
                    JOIN tag_associations ta ON sc.id = ta.entity_id
                    JOIN tags t ON ta.tag_id = t.id
                    WHERE t.name = ? AND ta.entity_type = 'swatch' AND sc.is_active = 1
                    ORDER BY sc.name ASC
                """, (tag_name,))
                
                rows = cursor.fetchall()
                return [SwatchCADCombo.from_db_row(row) for row in rows]
                
        except Exception as e:
            logger.error(f"Error getting combos by tag: {e}")
            return []
