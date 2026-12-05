"""
MySQL connection  (XAMPP / phpMyAdmin)

Shows: constructor, destructor, try / except / finally  (Unit 8)
"""

import mysql.connector

from medical.exceptions import DatabaseError
from medical.utils import read_config


class Database:
    def __init__(self, settings=None):
        """Constructor: read config.txt and open the connection."""
        self.settings = settings or read_config()
        self.conn = None
        self.connect()

    def connect(self):
        try:
            self.conn = mysql.connector.connect(
                host=self.settings["host"],
                port=self.settings["port"],
                user=self.settings["user"],
                password=self.settings["password"],
                database=self.settings["database"],
            )
        except mysql.connector.Error as e:
            raise DatabaseError(
                f"Cannot connect to MySQL. Is XAMPP running? ({e.msg})"
            )

    def _cursor(self):
        # Reconnect automatically if the connection was closed (e.g. timeout)
        if self.conn is None or not self.conn.is_connected():
            self.connect()
        return self.conn.cursor(dictionary=True)

    def fetch_all(self, query, params=()):
        """SELECT many rows -> list of dictionaries."""
        cursor = None
        try:
            cursor = self._cursor()
            cursor.execute(query, params)
            return cursor.fetchall()
        except mysql.connector.Error as e:
            raise DatabaseError(f"Query failed: {e.msg}")
        finally:
            if cursor is not None:       # finally ALWAYS runs
                cursor.close()

    def fetch_one(self, query, params=()):
        rows = self.fetch_all(query, params)
        return rows[0] if rows else None

    def execute(self, query, params=()):
        """INSERT / UPDATE / DELETE. Returns the new row id (for AUTO_INCREMENT)."""
        cursor = None
        try:
            cursor = self._cursor()
            cursor.execute(query, params)
            self.conn.commit()
            return cursor.lastrowid
        except mysql.connector.Error as e:
            self.conn.rollback()
            raise DatabaseError(f"Query failed: {e.msg}")
        finally:
            if cursor is not None:
                cursor.close()

    def close(self):
        if self.conn is not None and self.conn.is_connected():
            self.conn.close()

    def __del__(self):
        """Destructor: runs when the object is deleted -> close the connection."""
        try:
            self.close()
        except Exception:
            pass
