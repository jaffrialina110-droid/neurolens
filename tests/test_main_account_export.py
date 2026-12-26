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
                CREATE TABLE user_settings (
                    user_id TEXT PRIMARY KEY, language TEXT, created_at TEXT
                ) WITHOUT ROWID;
                CREATE TABLE users (
                    id TEXT PRIMARY KEY, username TEXT, email TEXT,
                    password_hash TEXT, password_salt TEXT,
                    display_name TEXT, role TEXT, created_at TEXT, active INTEGER
                );
                CREATE TABLE journal_entries (
                    id TEXT PRIMARY KEY, user_id TEXT, encrypted_content TEXT,
                    created_at TEXT, updated_at TEXT
                );
                CREATE TABLE ai_conversations (
                    id TEXT PRIMARY KEY, user_id TEXT, title TEXT,
                    created_at TEXT, updated_at TEXT
                );
                CREATE TABLE ai_messages (
                    id TEXT PRIMARY KEY, conversation_id TEXT, user_id TEXT,
                    role TEXT, content TEXT, created_at TEXT
                );
                CREATE TABLE ai_usage_daily (
                    user_id TEXT, usage_date TEXT, request_count INTEGER
                );
                CREATE TABLE ai_usage_reservations (
                    id TEXT PRIMARY KEY, user_id TEXT, usage_date TEXT,
                    status TEXT, created_at TEXT
                );
                CREATE TABLE audit_logs (
                    id TEXT PRIMARY KEY, user_id TEXT, action TEXT, created_at TEXT
                );
                CREATE TABLE challenge_results (
                    id TEXT PRIMARY KEY, user_id TEXT, challenge_type TEXT,
                    score REAL, details TEXT, created_at TEXT
                );
                CREATE TABLE recovery_checkins (
                    id INTEGER PRIMARY KEY, user_id TEXT, mood TEXT, craving_level INTEGER
                );
                CREATE TABLE recovery_goals (
                    id INTEGER PRIMARY KEY, user_id TEXT, goal_key TEXT, status TEXT
                );
                CREATE TABLE ebook_chapters (
                    id TEXT PRIMARY KEY, user_id TEXT, chapter_title TEXT,
                    encrypted_content TEXT, created_at TEXT, updated_at TEXT
                );
                CREATE TABLE journal_vault (
                    user_id TEXT PRIMARY KEY, pin_hash TEXT, recovery_hash TEXT,
                    pin_wrapped_key TEXT, recovery_wrapped_key TEXT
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
                "INSERT INTO user_settings VALUES (?,?,?)",
                ("A", "English", "2026-01-01"),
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
                "INSERT INTO ai_conversations VALUES (?,?,?,?,?)",
                ("cA", "A", "A's chat", "2026-01-03", "2026-01-03"),
            )
            conn.execute(
                "INSERT INTO ai_conversations VALUES (?,?,?,?,?)",
                ("cB", "B", "B's chat", "2026-01-03", "2026-01-03"),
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
                "INSERT INTO ai_usage_daily VALUES (?,?,?)",
                ("A", "2026-01-03", 4),
            )
            conn.execute(
                "INSERT INTO ai_usage_daily VALUES (?,?,?)",
                ("B", "2026-01-03", 7),
            )
            conn.execute(
                "INSERT INTO ai_usage_reservations VALUES (?,?,?,?,?)",
                ("rA", "A", "2026-01-03", "consumed", "2026-01-03T10:00:00"),
            )
            conn.execute(
                "INSERT INTO ai_usage_reservations VALUES (?,?,?,?,?)",
                ("rB", "B", "2026-01-03", "consumed", "2026-01-03T10:00:00"),
            )
            conn.execute(
                "INSERT INTO audit_logs VALUES (?,?,?,?)",
                ("lA", "A", "login", "2026-01-03"),
            )
            conn.executemany(
                "INSERT INTO challenge_results VALUES (?,?,?,?,?,?)",
                [
                    ("exercise-A", "A", "Adaptive Exercise — Attention", 245,
                     '{"level":2,"correct":4,"total":5,"accuracy":80}', "2026-01-05"),
                    ("exercise-B", "B", "Adaptive Exercise — Memory", 100,
                     '{"level":1,"correct":2,"total":5,"accuracy":40}', "2026-01-05"),
                ],
            )
            conn.execute(
                "INSERT INTO recovery_checkins VALUES (?,?,?,?)",
                (1, "A", "Good", 2),
            )
            conn.execute(
                "INSERT INTO recovery_goals VALUES (?,?,?,?)",
                (1, "A", "sleep", "Active"),
            )
            conn.execute(
                "INSERT INTO ebook_chapters VALUES (?,?,?,?,?,?)",
                ("eA", "A", "Private chapter", "encrypted-ebook-A", "2026-01-04", "2026-01-04"),
            )
            conn.execute(
                "INSERT INTO journal_vault VALUES (?,?,?,?,?)",
                ("A", "PIN_HASH_A", "RECOVERY_HASH_A", "WRAPPED_PIN_KEY_A", "WRAPPED_RECOVERY_KEY_A"),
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
        self.assertEqual(data["records"]["user_settings"][0]["language"], "English")
        self.assertEqual([r["id"] for r in data["records"]["journal_entries"]], ["jA"])
        self.assertEqual(
            [r["id"] for r in data["records"]["ai_conversations"]], ["cA"]
        )
        self.assertEqual([r["id"] for r in data["records"]["ai_messages"]], ["mA"])
        self.assertEqual(data["records"]["ai_usage_daily"][0]["request_count"], 4)
        self.assertEqual(data["records"]["ai_usage_reservations"][0]["status"], "consumed")
        self.assertEqual([r["id"] for r in data["records"]["audit_logs"]], ["lA"])
        self.assertEqual(
            [r["id"] for r in data["records"]["challenge_results"]], ["exercise-A"]
        )
        self.assertEqual(
            data["records"]["challenge_results"][0]["challenge_type"],
            "Adaptive Exercise — Attention",
        )
        self.assertNotIn("exercise-B", json.dumps(data))
        serialized = json.dumps(data)
        self.assertNotIn("B's chat", serialized)
        self.assertNotIn("private-B", serialized)
        self.assertNotIn('"request_count": 7', serialized)
        self.assertNotIn('"id": "rB"', serialized)
        self.assertNotIn("ciphertext-B", serialized)

    def test_export_never_includes_password_hash_or_salt(self):
        data = json.loads(build_main_account_export("A", self.connection))
        serialized = json.dumps(data)
        self.assertNotIn("HASH_A", serialized)
        self.assertNotIn("SALT_A", serialized)
        self.assertNotIn("password_hash", serialized)
        self.assertNotIn("password_salt", serialized)

    def test_unreviewed_sensitive_feature_tables_are_not_exported(self):
        data = json.loads(build_main_account_export("A", self.connection))
        records = data["records"]
        self.assertNotIn("recovery_checkins", records)
        self.assertNotIn("recovery_goals", records)
        self.assertNotIn("ebook_chapters", records)
        self.assertNotIn("journal_vault", records)
        serialized = json.dumps(data)
        for private_value in (
            "Private chapter", "encrypted-ebook-A", "PIN_HASH_A",
            "RECOVERY_HASH_A", "WRAPPED_PIN_KEY_A", "WRAPPED_RECOVERY_KEY_A",
        ):
            self.assertNotIn(private_value, serialized)

    def test_invalid_or_unknown_account_rejected(self):
        with self.assertRaises(ValueError):
            build_main_account_export("", self.connection)
        with self.assertRaises(ValueError):
            build_main_account_export("missing", self.connection)


if __name__ == "__main__":
    unittest.main()
