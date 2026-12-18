"""
Base Instructions management system for the Fabric Fusion web application.
Handles CRUD operations for base instructions.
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


class BaseInstruction:
    """Base instruction model for the instructions system."""
    
    def __init__(self, id: int = None, title: str = "", text: str = "", 
                 created_at: str = None, updated_at: str = None, is_active: bool = True):
        self.id = id
        self.title = title.strip()
        self.text = text.strip()
        self.created_at = created_at or datetime.utcnow().isoformat()
        self.updated_at = updated_at or datetime.utcnow().isoformat()
        self.is_active = is_active
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert instruction to dictionary."""
        return {
            'id': self.id,
            'title': self.title,
            'text': self.text,
            'created_at': self.created_at,
            'updated_at': self.updated_at,
            'is_active': self.is_active
        }
    
    @classmethod
    def from_db_row(cls, row: sqlite3.Row) -> 'BaseInstruction':
        """Create instruction from database row."""
        return cls(
            id=row['id'],
            title=row['title'],
            text=row['text'],
            created_at=row['created_at'],
            updated_at=row['updated_at'],
            is_active=bool(row['is_active'])
        )


class InstructionsManager:
    """Manages base instructions in the database."""
    
    def __init__(self):
        """Initialize instructions manager."""
        self.config = CONFIG
        self.db_path = Path(self.config["DB_DIR"]) / 'image_processing.sqlite3'
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Initialize database using dbjig
        self.dbjig = DbJig(
            db_file=str(self.db_path),
            loadsources=[str(Path(__file__).parent.parent / 'image_processing')]
        )
        logger.info(f"Initializing instructions database at: {self.db_path}")
        
        try:
            self.dbjig.upgrade(None)
            logger.info("✅ Instructions database initialized successfully")
        except Exception as e:
            logger.error(f"❌ Failed to initialize instructions database: {e}")
            raise
    
    @contextmanager
    def _get_db(self):
        """Context manager yielding a database connection that commits on success and always closes."""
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
    
    def create_instruction(self, title: str, text: str) -> Optional[BaseInstruction]:
        """Create a new base instruction."""
        title = title.strip()
        text = text.strip()
        
        if not title or not text:
            return None
        
        try:
            with self._get_db() as conn:
                cursor = conn.cursor()
                
                now = datetime.utcnow().isoformat()
                cursor.execute("""
                    INSERT INTO base_instructions (title, text, created_at, updated_at, is_active)
                    VALUES (?, ?, ?, ?, ?)
                """, (title, text, now, now, True))
                
                instruction_id = cursor.lastrowid
                conn.commit()
                
                # Return the created instruction
                cursor.execute("SELECT * FROM base_instructions WHERE id = ?", (instruction_id,))
                row = cursor.fetchone()
                return BaseInstruction.from_db_row(row) if row else None
                
        except Exception as e:
            logger.error(f"Error creating instruction '{title}': {e}")
            return None
    
    def get_instruction(self, instruction_id: int) -> Optional[BaseInstruction]:
        """Get an instruction by ID."""
        try:
            with self._get_db() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT * FROM base_instructions WHERE id = ?", (instruction_id,))
                row = cursor.fetchone()
                return BaseInstruction.from_db_row(row) if row else None
        except Exception as e:
            logger.error(f"Error getting instruction {instruction_id}: {e}")
            return None
    
    def get_all_instructions(self, active_only: bool = True) -> List[BaseInstruction]:
        """Get all instructions."""
        try:
            with self._get_db() as conn:
                cursor = conn.cursor()
                
                if active_only:
                    cursor.execute("SELECT * FROM base_instructions WHERE is_active = 1 ORDER BY title ASC")
                else:
                    cursor.execute("SELECT * FROM base_instructions ORDER BY title ASC")
                
                rows = cursor.fetchall()
                return [BaseInstruction.from_db_row(row) for row in rows]
        except Exception as e:
            logger.error(f"Error getting all instructions: {e}")
            return []
    
    def update_instruction(self, instruction_id: int, title: str = None, 
                          text: str = None, is_active: bool = None) -> Optional[BaseInstruction]:
        """Update an instruction."""
        try:
            with self._get_db() as conn:
                cursor = conn.cursor()
                
                # Build update query dynamically
                updates = []
                params = []
                
                if title is not None:
                    updates.append("title = ?")
                    params.append(title.strip())
                
                if text is not None:
                    updates.append("text = ?")
                    params.append(text.strip())
                
                if is_active is not None:
                    updates.append("is_active = ?")
                    params.append(is_active)
                
                if not updates:
                    return self.get_instruction(instruction_id)
                
                updates.append("updated_at = ?")
                params.append(datetime.utcnow().isoformat())
                params.append(instruction_id)
                
                cursor.execute(f"""
                    UPDATE base_instructions 
                    SET {', '.join(updates)}
                    WHERE id = ?
                """, params)
                
                conn.commit()
                return self.get_instruction(instruction_id)
                
        except Exception as e:
            logger.error(f"Error updating instruction {instruction_id}: {e}")
            return None
    
    def delete_instruction(self, instruction_id: int) -> bool:
        """Delete an instruction (soft delete by setting is_active to False)."""
        try:
            with self._get_db() as conn:
                cursor = conn.cursor()
                
                # Soft delete by setting is_active to False
                cursor.execute("""
                    UPDATE base_instructions 
                    SET is_active = 0, updated_at = ?
                    WHERE id = ?
                """, (datetime.utcnow().isoformat(), instruction_id))
                
                conn.commit()
                return cursor.rowcount > 0
                
        except Exception as e:
            logger.error(f"Error deleting instruction {instruction_id}: {e}")
            return False
    
    def hard_delete_instruction(self, instruction_id: int) -> bool:
        """Permanently delete an instruction from the database."""
        try:
            with self._get_db() as conn:
                cursor = conn.cursor()
                
                cursor.execute("DELETE FROM base_instructions WHERE id = ?", (instruction_id,))
                
                conn.commit()
                return cursor.rowcount > 0
                
        except Exception as e:
            logger.error(f"Error hard deleting instruction {instruction_id}: {e}")
            return False
    
    def search_instructions(self, query: str) -> List[BaseInstruction]:
        """Search instructions by title or text content."""
        try:
            with self._get_db() as conn:
                cursor = conn.cursor()
                
                search_term = f"%{query.strip()}%"
                cursor.execute("""
                    SELECT * FROM base_instructions 
                    WHERE (title LIKE ? OR text LIKE ?) AND is_active = 1
                    ORDER BY title ASC
                """, (search_term, search_term))
                
                rows = cursor.fetchall()
                return [BaseInstruction.from_db_row(row) for row in rows]
                
        except Exception as e:
            logger.error(f"Error searching instructions: {e}")
            return []
    
    def get_instruction_count(self) -> int:
        """Get the total count of active instructions."""
        try:
            with self._get_db() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT COUNT(*) FROM base_instructions WHERE is_active = 1")
                return cursor.fetchone()[0]
        except Exception as e:
            logger.error(f"Error getting instruction count: {e}")
            return 0
