"""
MySQL connection (XAMPP / phpMyAdmin).

autocommit is ON so every screen always sees the newest data.
For actions that change several tables together (invoice + items + stock),
use:
        with db.transaction():
            db.execute(...)
            db.execute(...)
If anything fails inside the block, all changes are rolled back.
"""

from contextlib import contextmanager

import mysql.connector

from medical.exceptions import DatabaseError
from medical.utils import read_config


class Database:
    def __init__(self, settings=None):
        self.settings = settings or read_config()
        self.conn = None
        self._in_transaction = False
        self.connect()

    def connect(self):
        try:
            self.conn = mysql.connector.connect(
                host=self.settings["host"], port=self.settings["port"],
                user=self.settings["user"], password=self.settings["password"],
                database=self.settings["database"], autocommit=True,
            )
        except mysql.connector.Error as e:
            raise DatabaseError(f"Cannot connect to MySQL. Is XAMPP running? ({e.msg})")

    def _cursor(self):
        if self.conn is None or not self.conn.is_connected():
            if self._in_transaction:
                raise DatabaseError("Database connection lost during a transaction.")
            self.connect()
        return self.conn.cursor(dictionary=True)

    def fetch_all(self, query, params=()):
        cursor = None
        try:
            cursor = self._cursor()
            cursor.execute(query, params)
            return cursor.fetchall()
        except mysql.connector.Error as e:
            raise DatabaseError(f"Query failed: {e.msg}")
        finally:
            if cursor is not None:
                cursor.close()

    def fetch_one(self, query, params=()):
        rows = self.fetch_all(query, params)
        return rows[0] if rows else None

    def fetch_value(self, query, params=(), default=None):
        row = self.fetch_one(query, params)
        if not row:
            return default
        value = list(row.values())[0]
        return default if value is None else value

    def execute(self, query, params=()):
        """INSERT / UPDATE / DELETE. Returns lastrowid."""
        cursor = None
        try:
            cursor = self._cursor()
            cursor.execute(query, params)
            return cursor.lastrowid
        except mysql.connector.IntegrityError as e:
            raise DatabaseError(f"Data conflict: {e.msg}")
        except mysql.connector.Error as e:
            raise DatabaseError(f"Query failed: {e.msg}")
        finally:
            if cursor is not None:
                cursor.close()

    @contextmanager
    def transaction(self):
        if self._in_transaction:          # nested call -> join outer transaction
            yield
            return
        self._cursor().close()            # make sure we are connected
        self.conn.start_transaction()
        self._in_transaction = True
        try:
            yield
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise
        finally:
            self._in_transaction = False

    def close(self):
        if self.conn is not None and self.conn.is_connected():
            self.conn.close()

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass
