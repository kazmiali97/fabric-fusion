"""
Models management system for the Fabric Fusion web application.
Handles CRUD operations for model images.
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


class Model:
    """Model class for the models system."""
    
    def __init__(self, id: int = None, name: str = "", file_path: str = "", 
                 file_url: str = "", file_size: int = None, mime_type: str = "",
                 created_at: str = None, updated_at: str = None, is_active: bool = True):
        self.id = id
        self.name = name.strip()
        self.file_path = file_path
        self.file_url = file_url
        self.file_size = file_size
        self.mime_type = mime_type
        self.created_at = created_at or datetime.utcnow().isoformat()
        self.updated_at = updated_at or datetime.utcnow().isoformat()
        self.is_active = is_active
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert model to dictionary."""
        return {
            'id': self.id,
            'name': self.name,
            'file_path': self.file_path,
            'file_url': self.file_url,
            'file_size': self.file_size,
            'mime_type': self.mime_type,
            'created_at': self.created_at,
            'updated_at': self.updated_at,
            'is_active': self.is_active
        }
    
    @classmethod
    def from_db_row(cls, row: sqlite3.Row) -> 'Model':
        """Create model from database row."""
        return cls(
            id=row['id'],
            name=row['name'],
            file_path=row['file_path'],
            file_url=row['file_url'],
            file_size=row['file_size'],
            mime_type=row['mime_type'],
            created_at=row['created_at'],
            updated_at=row['updated_at'],
            is_active=bool(row['is_active'])
        )


class ModelsManager:
    """Manages models in the database."""
    
    def __init__(self):
        """Initialize models manager."""
        self.config = CONFIG
        self.db_path = Path(self.config["DB_DIR"]) / 'image_processing.sqlite3'
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Initialize database using dbjig
        self.dbjig = DbJig(
            db_file=str(self.db_path),
            loadsources=[str(Path(__file__).parent.parent / 'image_processing')]
        )
        logger.info(f"Initializing models database at: {self.db_path}")
        
        try:
            self.dbjig.upgrade(None)
            logger.info("✅ Models database initialized successfully")
        except Exception as e:
            logger.error(f"❌ Failed to initialize models database: {e}")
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
    
    def create_model(self, name: str, file_path: str, file_url: str, 
                    file_size: int = None, mime_type: str = None) -> Optional[Model]:
        """Create a new model."""
        name = name.strip()
        
        if not name or not file_path or not file_url:
            logger.warning(f"Missing required fields: name={bool(name)}, file_path={bool(file_path)}, file_url={bool(file_url)}")
            return None
        
        # Validate URL format - should start with / or http:// or https://
        if file_url and not (file_url.startswith('/') or file_url.startswith('http://') or file_url.startswith('https://')):
            logger.error(f"Invalid file_url format: {file_url}")
            raise ValueError(f"Invalid file_url format. URL must start with '/', 'http://', or 'https://'. Got: {file_url[:50]}...")
        
        # Construct full file path if only filename is provided
        if not os.path.isabs(file_path):
            upload_folder = Path(self.config["UPLOAD_FOLDER"])
            full_file_path = str(upload_folder / file_path)
        else:
            full_file_path = file_path
        
        try:
            with self._get_db() as conn:
                cursor = conn.cursor()
                
                now = datetime.utcnow().isoformat()
                
                # Log the values being inserted for debugging
                logger.debug(f"Inserting model: name='{name}', file_url='{file_url}'")
                
                cursor.execute("""
                    INSERT INTO models (name, file_path, file_url, file_size, mime_type, created_at, updated_at, is_active)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (name, full_file_path, file_url, file_size, mime_type, now, now, True))
                
                model_id = cursor.lastrowid
                conn.commit()
                
                # Return the created model
                cursor.execute("SELECT * FROM models WHERE id = ?", (model_id,))
                row = cursor.fetchone()
                return Model.from_db_row(row) if row else None
                
        except sqlite3.IntegrityError as e:
            logger.error(f"Database integrity error creating model '{name}': {e}")
            logger.error(f"Values: name='{name}', file_url='{file_url}'")
            raise ValueError(f"Database constraint violation: {str(e)}")
        except ValueError as e:
            # Re-raise ValueError (from URL validation above)
            raise
        except Exception as e:
            error_msg = str(e)
            logger.error(f"Error creating model '{name}': {error_msg}", exc_info=True)
            logger.error(f"Values: name='{name}', file_path='{file_path}', file_url='{file_url}'")
            # Check if this is the pattern matching error
            if "did not match" in error_msg.lower() or "pattern" in error_msg.lower():
                raise ValueError(f"Invalid input format: {error_msg}. Please check that URLs and filenames are valid.")
            raise ValueError(f"Failed to create model: {error_msg}")
    
    def get_model(self, model_id: int) -> Optional[Model]:
        """Get a model by ID."""
        try:
            with self._get_db() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT * FROM models WHERE id = ?", (model_id,))
                row = cursor.fetchone()
                return Model.from_db_row(row) if row else None
        except Exception as e:
            logger.error(f"Error getting model {model_id}: {e}")
            return None
    
    def get_all_models(self, active_only: bool = True, page: int = 1, per_page: int = 12) -> Dict[str, Any]:
        """Get all models with pagination."""
        try:
            with self._get_db() as conn:
                cursor = conn.cursor()
                
                # Build base query
                base_query = "FROM models"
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
                    ORDER BY name ASC 
                    LIMIT ? OFFSET ?
                """
                cursor.execute(query, (per_page, offset))
                rows = cursor.fetchall()
                
                models = [Model.from_db_row(row) for row in rows]
                
                return {
                    'models': models,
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
            logger.error(f"Error getting paginated models: {e}")
            return {
                'models': [],
                'pagination': {
                    'page': 1,
                    'per_page': per_page,
                    'total_count': 0,
                    'total_pages': 0,
                    'has_prev': False,
                    'has_next': False
                }
            }
    
    def update_model(self, model_id: int, name: str = None, 
                    is_active: bool = None) -> Optional[Model]:
        """Update a model."""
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
                    return self.get_model(model_id)
                
                updates.append("updated_at = ?")
                params.append(datetime.utcnow().isoformat())
                params.append(model_id)
                
                cursor.execute(f"""
                    UPDATE models 
                    SET {', '.join(updates)}
                    WHERE id = ?
                """, params)
                
                conn.commit()
                return self.get_model(model_id)
                
        except Exception as e:
            logger.error(f"Error updating model {model_id}: {e}")
            return None
    
    def delete_model(self, model_id: int) -> bool:
        """Delete a model (soft delete by setting is_active to False)."""
        try:
            with self._get_db() as conn:
                cursor = conn.cursor()
                
                # Soft delete by setting is_active to False
                cursor.execute("""
                    UPDATE models 
                    SET is_active = 0, updated_at = ?
                    WHERE id = ?
                """, (datetime.utcnow().isoformat(), model_id))
                
                conn.commit()
                return cursor.rowcount > 0
                
        except Exception as e:
            logger.error(f"Error deleting model {model_id}: {e}")
            return False
    
    def hard_delete_model(self, model_id: int) -> bool:
        """Permanently delete a model from the database."""
        try:
            with self._get_db() as conn:
                cursor = conn.cursor()
                
                # Get model info before deletion for file cleanup
                model = self.get_model(model_id)
                if not model:
                    return False
                
                # Delete from database
                cursor.execute("DELETE FROM models WHERE id = ?", (model_id,))
                
                conn.commit()
                
                # Clean up file if it exists
                if model.file_path and os.path.exists(model.file_path):
                    try:
                        os.remove(model.file_path)
                        logger.info(f"Deleted model file: {model.file_path}")
                    except Exception as e:
                        logger.warning(f"Could not delete model file {model.file_path}: {e}")
                
                return True
                
        except Exception as e:
            logger.error(f"Error hard deleting model {model_id}: {e}")
            return False
    
    def search_models(self, query: str) -> List[Model]:
        """Search models by name."""
        try:
            with self._get_db() as conn:
                cursor = conn.cursor()
                
                search_term = f"%{query.strip()}%"
                cursor.execute("""
                    SELECT * FROM models 
                    WHERE name LIKE ? AND is_active = 1
                    ORDER BY name ASC
                """, (search_term,))
                
                rows = cursor.fetchall()
                return [Model.from_db_row(row) for row in rows]
                
        except Exception as e:
            logger.error(f"Error searching models: {e}")
            return []
    
    def get_model_count(self) -> int:
        """Get the total count of active models."""
        try:
            with self._get_db() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT COUNT(*) FROM models WHERE is_active = 1")
                return cursor.fetchone()[0]
        except Exception as e:
            logger.error(f"Error getting model count: {e}")
            return 0
    
    def get_models_by_tag(self, tag_name: str) -> List[Model]:
        """Get models that have a specific tag."""
        try:
            with self._get_db() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT m.* FROM models m
                    JOIN tag_associations ta ON m.id = ta.entity_id
                    JOIN tags t ON ta.tag_id = t.id
                    WHERE t.name = ? AND ta.entity_type = 'model' AND m.is_active = 1
                    ORDER BY m.name ASC
                """, (tag_name,))
                
                rows = cursor.fetchall()
                return [Model.from_db_row(row) for row in rows]
                
        except Exception as e:
            logger.error(f"Error getting models by tag: {e}")
            return []
