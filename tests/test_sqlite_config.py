"""Tests for shared SQLite connection configuration."""

import sqlite3
import unittest

from modules.sqlite_config import configure_sqlite_connection


class SQLiteConfigurationTests(unittest.TestCase):
    def test_enables_foreign_keys_on_connection(self):
        connection = sqlite3.connect(":memory:")
        try:
            self.assertIs(configure_sqlite_connection(connection), connection)
            self.assertEqual(connection.execute("PRAGMA foreign_keys").fetchone()[0], 1)
        finally:
            connection.close()

    def test_foreign_key_cascade_is_enforced(self):
        connection = configure_sqlite_connection(sqlite3.connect(":memory:"))
        try:
            connection.executescript("""
                CREATE TABLE users (id TEXT PRIMARY KEY);
                CREATE TABLE private_records (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
                );
            """)
            connection.execute("INSERT INTO users (id) VALUES (?)", ("user-a",))
            connection.execute("INSERT INTO private_records (id, user_id) VALUES (?, ?)", ("record-a", "user-a"))
            connection.execute("DELETE FROM users WHERE id = ?", ("user-a",))
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM private_records").fetchone()[0], 0)
        finally:
            connection.close()

    def test_rejects_orphaned_foreign_key_insert(self):
        connection = configure_sqlite_connection(sqlite3.connect(":memory:"))
        try:
            connection.executescript("""
                CREATE TABLE users (id TEXT PRIMARY KEY);
                CREATE TABLE private_records (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    FOREIGN KEY(user_id) REFERENCES users(id)
                );
            """)
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute("INSERT INTO private_records (id, user_id) VALUES (?, ?)", ("record-a", "missing-user"))
        finally:
            connection.close()


if __name__ == "__main__":
    unittest.main()
