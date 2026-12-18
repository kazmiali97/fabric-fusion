#!/usr/bin/env python3
"""
Database migration script to add timeout_minutes column to existing databases.
"""

import sqlite3
import os
from pathlib import Path


def migrate_database(db_path: str):
    """Add timeout_minutes column to existing database if it doesn't exist."""
    
    if not os.path.exists(db_path):
        print(f"Database file {db_path} does not exist. No migration needed.")
        return
    
    print(f"Migrating database: {db_path}")
    
    with sqlite3.connect(db_path) as conn:
        # Check if timeout_minutes column already exists
        cursor = conn.execute("PRAGMA table_info(dashboard_jobs)")
        columns = [column[1] for column in cursor.fetchall()]
        
        if 'timeout_minutes' in columns:
            print("✓ timeout_minutes column already exists. No migration needed.")
            return
        
        # Add the column
        print("Adding timeout_minutes column...")
        conn.execute("ALTER TABLE dashboard_jobs ADD COLUMN timeout_minutes INTEGER DEFAULT 4")
        
        # Verify the column was added
        cursor = conn.execute("PRAGMA table_info(dashboard_jobs)")
        columns = [column[1] for column in cursor.fetchall()]
        
        if 'timeout_minutes' in columns:
            print("✓ timeout_minutes column successfully added!")
        else:
            print("✗ Failed to add timeout_minutes column")


def main():
    """Run migration on the dashboard database."""
    
    # Find the database file
    db_path = "volatile/dashboard.db"
    
    if not os.path.exists(db_path):
        # Try alternative locations
        possible_paths = [
            "src/web/dashboard.db",
            "dashboard.db",
            "volatile/web/dashboard.db"
        ]
        
        for path in possible_paths:
            if os.path.exists(path):
                db_path = path
                break
        else:
            print("No dashboard database found. Creating new database will include the column.")
            return
    
    migrate_database(db_path)


if __name__ == "__main__":
    main() 