"""
Manages SQLite database connections and operations.
"""

import sqlite3
import logging
from typing import Optional, Dict, Any, List, Tuple
from pathlib import Path
from contextlib import contextmanager

from .models import create_tables

logger = logging.getLogger(__name__)


class DBManager:
    """SQLite database manager with connection pooling."""
    
    def __init__(self, db_path: str):
        """
        Initializes database and creates tables if needed.
        
        Parameters:
            db_path (string): Path to SQLite database file
        """
        self.db_path = db_path
        self._connection: Optional[sqlite3.Connection] = None
        
        # Ensure directory exists
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        
        # Initialize database
        self._init_db()
    
    def _init_db(self):
        """Initializes database with schema."""
        with self._get_connection() as conn:
            create_tables(conn)
            conn.commit()
        logger.info(f"Database initialized at {self.db_path}")
    
    @contextmanager
    def _get_connection(self):
        """Context manager for database connections."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row  # Enable dict-like access
        try:
            yield conn
        finally:
            conn.close()
    
    def execute(self, query: str, params: Tuple = ()) -> sqlite3.Cursor:
        """
        Executes SQL query with parameters.
        
        Parameters:
            query (string): SQL query
            params (tuple): Query parameters
            
        Returns:
            cursor: SQLite cursor result
        """
        with self._get_connection() as conn:
            cursor = conn.execute(query, params)
            conn.commit()
            return cursor
    
    def execute_many(self, query: str, params_list: List[Tuple]) -> sqlite3.Cursor:
        """Executes query with multiple parameter sets."""
        with self._get_connection() as conn:
            cursor = conn.executemany(query, params_list)
            conn.commit()
            return cursor
    
    def fetch_one(self, query: str, params: Tuple = ()) -> Optional[Dict[str, Any]]:
        """
        Fetches single row as dictionary.
        
        Parameters:
            query (string): SQL query
            params (tuple): Query parameters
            
        Returns:
            dict: Row data or None
        """
        with self._get_connection() as conn:
            cursor = conn.execute(query, params)
            row = cursor.fetchone()
            return dict(row) if row else None
    
    def fetch_all(self, query: str, params: Tuple = ()) -> List[Dict[str, Any]]:
        """
        Fetches all matching rows.
        
        Parameters:
            query (string): SQL query
            params (tuple): Query parameters
            
        Returns:
            list: List of row dicts
        """
        with self._get_connection() as conn:
            cursor = conn.execute(query, params)
            rows = cursor.fetchall()
            return [dict(row) for row in rows]
    
    def insert(self, table: str, data: Dict[str, Any]) -> int:
        """
        Inserts row and returns ID.
        
        Parameters:
            table (string): Table name
            data (dict): Column-value pairs
            
        Returns:
            int: Last row ID
        """
        columns = ", ".join(data.keys())
        placeholders = ", ".join(["?" for _ in data])
        query = f"INSERT INTO {table} ({columns}) VALUES ({placeholders})"
        
        with self._get_connection() as conn:
            cursor = conn.execute(query, tuple(data.values()))
            conn.commit()
            return cursor.lastrowid
    
    def update(
        self,
        table: str,
        data: Dict[str, Any],
        where: str,
        where_params: Tuple = ()
    ) -> int:
        """
        Updates rows matching condition.
        
        Parameters:
            table: Table name
            data: Column-value pairs to update
            where: WHERE clause
            where_params: Parameters for WHERE clause
            
        Returns:
            int: Number of rows affected
        """
        set_clause = ", ".join([f"{k} = ?" for k in data.keys()])
        query = f"UPDATE {table} SET {set_clause} WHERE {where}"
        
        with self._get_connection() as conn:
            cursor = conn.execute(query, tuple(data.values()) + where_params)
            conn.commit()
            return cursor.rowcount
    
    def delete(self, table: str, where: str, params: Tuple = ()) -> int:
        """
        Deletes rows matching condition.
        
        Parameters:
            table: Table name
            where: WHERE clause
            params: Query parameters
            
        Returns:
            int: Number of rows deleted
        """
        query = f"DELETE FROM {table} WHERE {where}"
        
        with self._get_connection() as conn:
            cursor = conn.execute(query, params)
            conn.commit()
            return cursor.rowcount
    
    def count(self, table: str, where: Optional[str] = None, params: Tuple = ()) -> int:
        """Counts rows in table."""
        query = f"SELECT COUNT(*) FROM {table}"
        if where:
            query += f" WHERE {where}"
        
        result = self.fetch_one(query, params)
        return result["COUNT(*)"] if result else 0
    
    def table_exists(self, table_name: str) -> bool:
        """Checks if table exists."""
        result = self.fetch_one(
            "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
            (table_name,)
        )
        return result is not None
    
    def get_table_info(self, table_name: str) -> List[Dict[str, Any]]:
        """Returns column information for a table."""
        return self.fetch_all(f"PRAGMA table_info({table_name})")
    
    def vacuum(self):
        """Optimizes database file size."""
        with self._get_connection() as conn:
            conn.execute("VACUUM")
        logger.info("Database vacuumed")
    
    def backup(self, backup_path: str):
        """Creates database backup."""
        import shutil
        shutil.copy2(self.db_path, backup_path)
        logger.info(f"Database backed up to {backup_path}")


def init_database(db_path: str = "./data/contacts.db") -> DBManager:
    """
    Initializes and returns database manager.
    
    Parameters:
        db_path: Path to database file
        
    Returns:
        DBManager instance
    """
    return DBManager(db_path)


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Database management")
    parser.add_argument("--init", action="store_true", help="Initialize database")
    parser.add_argument("--path", default="./data/contacts.db", help="Database path")
    
    args = parser.parse_args()
    
    if args.init:
        db = DBManager(args.path)
        print(f"Database initialized at {args.path}")
        
        # Show table info
        for table in ["contacts", "calls", "messages", "campaigns", "campaign_contacts"]:
            if db.table_exists(table):
                print(f"\n{table}:")
                for col in db.get_table_info(table):
                    print(f"  - {col['name']} ({col['type']})")
