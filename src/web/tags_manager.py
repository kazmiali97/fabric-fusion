"""
Tags management system for the Fabric Fusion web application.
Handles CRUD operations for tags and tag associations.
"""

import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional, List
from totodev.dbjig import DbJig
from totodev.logger import MyLogger

from src.config_apply import CONFIG

# Initialize logger
logger = MyLogger.shared_logger()


class Tag:
    """Tag model for the tags system."""
    
    def __init__(self, id: int = None, name: str = "", count: int = 0, 
                 created_at: str = None, updated_at: str = None):
        self.id = id
        self.name = name.lower().strip()  # Normalize tag names
        self.count = count
        self.created_at = created_at or datetime.utcnow().isoformat()
        self.updated_at = updated_at or datetime.utcnow().isoformat()
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert tag to dictionary."""
        return {
            'id': self.id,
            'name': self.name,
            'count': self.count,
            'created_at': self.created_at,
            'updated_at': self.updated_at
        }
    
    @classmethod
    def from_db_row(cls, row: sqlite3.Row) -> 'Tag':
        """Create tag from database row."""
        return cls(
            id=row['id'],
            name=row['name'],
            count=row['count'],
            created_at=row['created_at'],
            updated_at=row['updated_at']
        )


class TagAssociation:
    """Tag association model for many-to-many relationships."""
    
    def __init__(self, id: int = None, tag_id: int = None, entity_type: str = "", 
                 entity_id: str = "", created_at: str = None):
        self.id = id
        self.tag_id = tag_id
        self.entity_type = entity_type
        self.entity_id = entity_id
        self.created_at = created_at or datetime.utcnow().isoformat()
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert tag association to dictionary."""
        return {
            'id': self.id,
            'tag_id': self.tag_id,
            'entity_type': self.entity_type,
            'entity_id': self.entity_id,
            'created_at': self.created_at
        }


class TagsManager:
    """Manages tags and tag associations in the database."""
    
    def __init__(self):
        """Initialize tags manager."""
        self.config = CONFIG
        self.db_path = Path(self.config["DB_DIR"]) / 'image_processing.sqlite3'
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Initialize database using dbjig
        self.dbjig = DbJig(
            db_file=str(self.db_path),
            loadsources=[str(Path(__file__).parent.parent / 'image_processing')]
        )
        logger.info(f"Initializing tags database at: {self.db_path}")
        
        try:
            self.dbjig.upgrade(None)
            logger.info("✅ Tags database initialized successfully")
        except Exception as e:
            logger.error(f"❌ Failed to initialize tags database: {e}")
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
    
    def create_tag(self, name: str) -> Optional[Tag]:
        """Create a new tag."""
        name = name.lower().strip()
        if not name:
            return None
        
        try:
            with self._get_db() as conn:
                cursor = conn.cursor()
                
                # Check if tag already exists
                cursor.execute("SELECT * FROM tags WHERE name = ?", (name,))
                existing = cursor.fetchone()
                if existing:
                    return Tag.from_db_row(existing)
                
                # Create new tag
                now = datetime.utcnow().isoformat()
                cursor.execute("""
                    INSERT INTO tags (name, count, created_at, updated_at)
                    VALUES (?, 0, ?, ?)
                """, (name, now, now))
                
                tag_id = cursor.lastrowid
                conn.commit()
                
                # Return the created tag
                cursor.execute("SELECT * FROM tags WHERE id = ?", (tag_id,))
                row = cursor.fetchone()
                return Tag.from_db_row(row) if row else None
                
        except Exception as e:
            logger.error(f"Error creating tag '{name}': {e}")
            return None
    
    def get_tag(self, tag_id: int) -> Optional[Tag]:
        """Get a tag by ID."""
        try:
            with self._get_db() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT * FROM tags WHERE id = ?", (tag_id,))
                row = cursor.fetchone()
                return Tag.from_db_row(row) if row else None
        except Exception as e:
            logger.error(f"Error getting tag {tag_id}: {e}")
            return None
    
    def get_tag_by_name(self, name: str) -> Optional[Tag]:
        """Get a tag by name."""
        name = name.lower().strip()
        try:
            with self._get_db() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT * FROM tags WHERE name = ?", (name,))
                row = cursor.fetchone()
                return Tag.from_db_row(row) if row else None
        except Exception as e:
            logger.error(f"Error getting tag '{name}': {e}")
            return None
    
    def get_all_tags(self) -> List[Tag]:
        """Get all tags."""
        try:
            with self._get_db() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT * FROM tags ORDER BY name ASC")
                rows = cursor.fetchall()
                return [Tag.from_db_row(row) for row in rows]
        except Exception as e:
            logger.error(f"Error getting all tags: {e}")
            return []
    
    def update_tag(self, tag_id: int, name: str = None, count: int = None) -> Optional[Tag]:
        """Update a tag."""
        try:
            with self._get_db() as conn:
                cursor = conn.cursor()
                
                # Build update query dynamically
                updates = []
                params = []
                
                if name is not None:
                    updates.append("name = ?")
                    params.append(name.lower().strip())
                
                if count is not None:
                    updates.append("count = ?")
                    params.append(count)
                
                if not updates:
                    return self.get_tag(tag_id)
                
                updates.append("updated_at = ?")
                params.append(datetime.utcnow().isoformat())
                params.append(tag_id)
                
                cursor.execute(f"""
                    UPDATE tags 
                    SET {', '.join(updates)}
                    WHERE id = ?
                """, params)
                
                conn.commit()
                return self.get_tag(tag_id)
                
        except Exception as e:
            logger.error(f"Error updating tag {tag_id}: {e}")
            return None
    
    def delete_tag(self, tag_id: int) -> bool:
        """Delete a tag and all its associations."""
        try:
            with self._get_db() as conn:
                cursor = conn.cursor()
                
                # Delete tag associations first (foreign key constraint)
                cursor.execute("DELETE FROM tag_associations WHERE tag_id = ?", (tag_id,))
                
                # Delete the tag
                cursor.execute("DELETE FROM tags WHERE id = ?", (tag_id,))
                
                conn.commit()
                return cursor.rowcount > 0
                
        except Exception as e:
            logger.error(f"Error deleting tag {tag_id}: {e}")
            return False
    
    def add_tag_association(self, tag_id: int, entity_type: str, entity_id: str) -> bool:
        """Add a tag association."""
        try:
            with self._get_db() as conn:
                cursor = conn.cursor()
                
                # Check if association already exists
                cursor.execute("""
                    SELECT id FROM tag_associations 
                    WHERE tag_id = ? AND entity_type = ? AND entity_id = ?
                """, (tag_id, entity_type, entity_id))
                
                if cursor.fetchone():
                    return True  # Already exists
                
                # Create association
                cursor.execute("""
                    INSERT INTO tag_associations (tag_id, entity_type, entity_id, created_at)
                    VALUES (?, ?, ?, ?)
                """, (tag_id, entity_type, entity_id, datetime.utcnow().isoformat()))
                
                # Update tag count
                cursor.execute("""
                    UPDATE tags 
                    SET count = count + 1, updated_at = ?
                    WHERE id = ?
                """, (datetime.utcnow().isoformat(), tag_id))
                
                conn.commit()
                return True
                
        except Exception as e:
            logger.error(f"Error adding tag association: {e}")
            return False
    
    def remove_tag_association(self, tag_id: int, entity_type: str, entity_id: str) -> bool:
        """Remove a tag association."""
        try:
            with self._get_db() as conn:
                cursor = conn.cursor()
                
                # Remove association
                cursor.execute("""
                    DELETE FROM tag_associations 
                    WHERE tag_id = ? AND entity_type = ? AND entity_id = ?
                """, (tag_id, entity_type, entity_id))
                
                if cursor.rowcount > 0:
                    # Update tag count
                    cursor.execute("""
                        UPDATE tags 
                        SET count = count - 1, updated_at = ?
                        WHERE id = ?
                    """, (datetime.utcnow().isoformat(), tag_id))
                    
                    conn.commit()
                    return True
                
                return False
                
        except Exception as e:
            logger.error(f"Error removing tag association: {e}")
            return False
    
    def get_entity_tags(self, entity_type: str, entity_id: str) -> List[Tag]:
        """Get all tags for a specific entity."""
        try:
            with self._get_db() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT t.* FROM tags t
                    JOIN tag_associations ta ON t.id = ta.tag_id
                    WHERE ta.entity_type = ? AND ta.entity_id = ?
                    ORDER BY t.name ASC
                """, (entity_type, entity_id))
                
                rows = cursor.fetchall()
                return [Tag.from_db_row(row) for row in rows]
                
        except Exception as e:
            logger.error(f"Error getting entity tags: {e}")
            return []
    
    def update_entity_tags(self, entity_type: str, entity_id: str, tag_names: List[str]) -> bool:
        """Update all tags for an entity (replaces existing tags)."""
        try:
            logger.info(f"Updating tags for {entity_type}:{entity_id} with tags: {tag_names}")
            
            with self._get_db() as conn:
                cursor = conn.cursor()
                
                # Start transaction
                cursor.execute("BEGIN TRANSACTION")
                
                try:
                    # Remove existing associations
                    cursor.execute("""
                        DELETE FROM tag_associations 
                        WHERE entity_type = ? AND entity_id = ?
                    """, (entity_type, entity_id))
                    
                    # Add new associations
                    for tag_name in tag_names:
                        tag_name = tag_name.lower().strip()
                        if not tag_name:
                            continue
                        
                        # Get or create tag within the same transaction
                        cursor.execute("SELECT * FROM tags WHERE name = ?", (tag_name,))
                        tag_row = cursor.fetchone()
                        
                        if not tag_row:
                            # Create new tag
                            now = datetime.utcnow().isoformat()
                            cursor.execute("""
                                INSERT INTO tags (name, count, created_at, updated_at)
                                VALUES (?, 0, ?, ?)
                            """, (tag_name, now, now))
                            tag_id = cursor.lastrowid
                            logger.info(f"Created new tag: {tag_name} with ID: {tag_id}")
                        else:
                            tag_id = tag_row['id']
                            logger.info(f"Using existing tag: {tag_name} with ID: {tag_id}")
                        
                        # Add association
                        cursor.execute("""
                            INSERT OR IGNORE INTO tag_associations (tag_id, entity_type, entity_id, created_at)
                            VALUES (?, ?, ?, ?)
                        """, (tag_id, entity_type, entity_id, datetime.utcnow().isoformat()))
                    
                    # Update tag counts
                    cursor.execute("""
                        UPDATE tags 
                        SET count = (
                            SELECT COUNT(*) FROM tag_associations ta 
                            WHERE ta.tag_id = tags.id
                        ), updated_at = ?
                    """, (datetime.utcnow().isoformat(),))
                    
                    # Commit transaction
                    cursor.execute("COMMIT")
                    logger.info(f"Successfully updated tags for {entity_type}:{entity_id}")
                    return True
                    
                except Exception as e:
                    # Rollback on error
                    cursor.execute("ROLLBACK")
                    logger.error(f"Error in transaction, rolled back: {e}")
                    raise e
                
        except sqlite3.OperationalError as e:
            if "database is locked" in str(e):
                logger.error(f"Database is locked when updating entity tags for {entity_type}:{entity_id}")
            else:
                logger.error(f"SQLite operational error updating entity tags: {e}")
            return False
        except Exception as e:
            logger.error(f"Error updating entity tags: {e}")
            return False

    def purge_orphaned_associations_and_recalculate_counts(self) -> int:
        """Remove tag_associations whose entity no longer exists (model or swatch purged), then recalculate all tag counts.
        Call this after the purging service deletes orphaned models or swatch_cad_combos.
        Returns number of orphaned associations deleted.
        """
        try:
            with self._get_db() as conn:
                cursor = conn.cursor()
                # Delete associations for models that no longer exist (same DB has models + tag_associations)
                cursor.execute("""
                    DELETE FROM tag_associations
                    WHERE entity_type = 'model'
                    AND entity_id NOT IN (SELECT id FROM models)
                """)
                deleted_models = cursor.rowcount
                # Delete associations for swatch_cad_combos that no longer exist
                cursor.execute("""
                    DELETE FROM tag_associations
                    WHERE entity_type = 'swatch'
                    AND entity_id NOT IN (SELECT id FROM swatch_cad_combos)
                """)
                deleted_swatches = cursor.rowcount
                total_deleted = deleted_models + deleted_swatches
                if total_deleted > 0:
                    # Recalculate all tag counts from current tag_associations
                    cursor.execute("""
                        UPDATE tags
                        SET count = (
                            SELECT COUNT(*) FROM tag_associations ta
                            WHERE ta.tag_id = tags.id
                        ), updated_at = ?
                    """, (datetime.utcnow().isoformat(),))
                    conn.commit()
                    logger.info(
                        f"Purged {deleted_models} orphaned model tag associations, "
                        f"{deleted_swatches} orphaned swatch tag associations; recalculated tag counts"
                    )
                return total_deleted
        except Exception as e:
            logger.error(f"Error purging orphaned tag associations: {e}")
            return 0
