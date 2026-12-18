"""Tests for main-app account data export isolation and secret exclusion."""
import json
import os
import sqlite3
import tempfile
import unittest

from modules.main_account_export import build_main_account_export


class MainAccountExportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "export.sqlite3")
        with self.connection() as conn:
            conn.executescript("""
                CREATE TABLE users (
                    id TEXT PRIMARY KEY, username TEXT, email TEXT,
                    password_hash TEXT, password_salt TEXT,
                    display_name TEXT, role TEXT, created_at TEXT, active INTEGER
                );
                CREATE TABLE journal_entries (
                    id TEXT PRIMARY KEY, user_id TEXT, encrypted_content TEXT,
                    created_at TEXT, updated_at TEXT
                );
                CREATE TABLE ai_messages (
                    id TEXT PRIMARY KEY, conversation_id TEXT, user_id TEXT,
                    role TEXT, content TEXT, created_at TEXT
                );
                CREATE TABLE audit_logs (
                    id TEXT PRIMARY KEY, user_id TEXT, action TEXT, created_at TEXT
                );
            """)
            conn.executemany(
                "INSERT INTO users VALUES (?,?,?,?,?,?,?,?,?)",
                [
                    ("A", "a-user", "a@example.test", "HASH_A", "SALT_A", "A", "user", "2026-01-01", 1),
                    ("B", "b-user", "b@example.test", "HASH_B", "SALT_B", "B", "user", "2026-01-01", 1),
                ],
            )
            conn.execute(
                "INSERT INTO journal_entries VALUES (?,?,?,?,?)",
                ("jA", "A", "ciphertext-A", "2026-01-02", "2026-01-02"),
            )
            conn.execute(
                "INSERT INTO journal_entries VALUES (?,?,?,?,?)",
                ("jB", "B", "ciphertext-B", "2026-01-02", "2026-01-02"),
            )
            conn.execute(
                "INSERT INTO ai_messages VALUES (?,?,?,?,?,?)",
                ("mA", "cA", "A", "user", "private-A", "2026-01-03"),
            )
            conn.execute(
                "INSERT INTO ai_messages VALUES (?,?,?,?,?,?)",
                ("mB", "cB", "B", "user", "private-B", "2026-01-03"),
            )
            conn.execute(
                "INSERT INTO audit_logs VALUES (?,?,?,?)",
                ("lA", "A", "login", "2026-01-03"),
            )

    def tearDown(self):
        self.tmp.cleanup()

    def connection(self):
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    def test_export_contains_only_requesting_users_records(self):
        data = json.loads(build_main_account_export("A", self.connection))
        self.assertEqual(data["account"]["email"], "a@example.test")
        self.assertEqual([r["id"] for r in data["records"]["journal_entries"]], ["jA"])
        self.assertEqual([r["id"] for r in data["records"]["ai_messages"]], ["mA"])
        self.assertEqual([r["id"] for r in data["records"]["audit_logs"]], ["lA"])
        serialized = json.dumps(data)
        self.assertNotIn("private-B", serialized)
        self.assertNotIn("ciphertext-B", serialized)

    def test_export_never_includes_password_hash_or_salt(self):
        data = json.loads(build_main_account_export("A", self.connection))
        serialized = json.dumps(data)
        self.assertNotIn("HASH_A", serialized)
        self.assertNotIn("SALT_A", serialized)
        self.assertNotIn("password_hash", serialized)
        self.assertNotIn("password_salt", serialized)

    def test_invalid_or_unknown_account_rejected(self):
        with self.assertRaises(ValueError):
            build_main_account_export("", self.connection)
        with self.assertRaises(ValueError):
            build_main_account_export("missing", self.connection)


if __name__ == "__main__":
    unittest.main()
