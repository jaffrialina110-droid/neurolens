"""Atomic private-journal write and idle-session regression tests."""

import ast
import base64
from datetime import datetime, timedelta
import secrets
import sqlite3
import tempfile
import unittest
from pathlib import Path


class SessionState(dict):
    __getattr__ = dict.get

    def __setattr__(self, key, value):
        self[key] = value

    def __delattr__(self, key):
        del self[key]


class PrivateJournalAtomicityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(app_path.read_text(encoding="utf-8"))
        wanted = {
            "clear_private_session",
            "private_session_active",
            "save_private_journal_entry",
            "delete_private_journal_entry",
            "get_private_journal_entries",
        }
        definitions = [
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name in wanted
        ]
        found = {node.name for node in definitions}
        if found != wanted:
            raise AssertionError(
                f"Missing production helpers: {sorted(wanted - found)}"
            )
        module = ast.Module(body=definitions, type_ignores=[])
        ast.fix_missing_locations(module)
        cls.code = compile(module, str(app_path), "exec")

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.path = Path(self.temp_dir.name) / "journal.sqlite3"
        connection = sqlite3.connect(self.path)
        connection.executescript("""
            CREATE TABLE journal_entries (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                encrypted_content TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE audit_logs (
                id TEXT PRIMARY KEY,
                user_id TEXT,
                action TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            INSERT INTO journal_entries VALUES
                ('entry-a', 'user-a', 'ciphertext', '2026-01-01', '2026-01-01'),
                ('entry-b', 'user-b', 'other-ciphertext', '2026-01-01', '2026-01-01');
        """)
        connection.commit()
        connection.close()

        def connect():
            return sqlite3.connect(self.path)

        self.state = SessionState(
            user_id="user-a",
            private_unlocked=True,
            private_last_activity=datetime.now(),
            private_master_key=base64.urlsafe_b64encode(b"j" * 32).decode("ascii"),
        )
        def fetch_all(query, values):
            connection = connect()
            try:
                return [
                    dict(zip(("id", "encrypted_content", "created_at"), row))
                    for row in connection.execute(query, values).fetchall()
                ]
            finally:
                connection.close()

        self.namespace = {
            "st": type("StreamlitStub", (), {})(),
            "sqlite3": sqlite3,
            "base64": base64,
            "secrets": secrets,
            "datetime": datetime,
            "get_local_db": connect,
            "require_login": lambda: True,
            "private_session_active": lambda: True,
            "encrypt_private_data": lambda content, key: "encrypted:" + content,
            "db_fetch_all": fetch_all,
            "decrypt_private_data": lambda content, key: content.replace("encrypted:", ""),
        }
        self.namespace["st"].session_state = self.state
        self.namespace["st"].rerun = lambda: None
        self.namespace["st"].warning = lambda message: None
        self.namespace["st"].error = lambda message: None
        exec(self.code, self.namespace)
        self.save = self.namespace["save_private_journal_entry"]
        self.delete = self.namespace["delete_private_journal_entry"]
        self.active = self.namespace["private_session_active"]
        self.read = self.namespace["get_private_journal_entries"]

    def tearDown(self):
        self.temp_dir.cleanup()

    def rows(self):
        connection = sqlite3.connect(self.path)
        try:
            return (
                connection.execute(
                    "SELECT id, user_id, encrypted_content FROM journal_entries ORDER BY id"
                ).fetchall(),
                connection.execute(
                    "SELECT user_id, action FROM audit_logs ORDER BY action"
                ).fetchall(),
            )
        finally:
            connection.close()


    def test_read_returns_only_the_current_users_entries(self):
        connection = sqlite3.connect(self.path)
        connection.execute(
            "INSERT INTO journal_entries VALUES (?, ?, ?, ?, ?)",
            ("entry-a2", "user-a", "encrypted:second", "2026-01-02", "2026-01-02"),
        )
        connection.commit()
        connection.close()

        entries = self.read()

        self.assertEqual({entry["id"] for entry in entries}, {"entry-a", "entry-a2"})
        self.assertTrue(all(entry["content"] == "ciphertext" or entry["content"] == "second" for entry in entries))
        self.assertNotIn("entry-b", {entry["id"] for entry in entries})

    def test_save_commits_entry_and_audit_together(self):
        self.assertTrue(self.save("private thought"))
        entries, audits = self.rows()
        self.assertEqual(len(entries), 3)
        self.assertTrue(any(row[2] == "encrypted:private thought" for row in entries))
        self.assertEqual(audits, [("user-a", "private_journal_entry_saved")])

    def test_save_audit_failure_rolls_back_entry(self):
        connection = sqlite3.connect(self.path)
        connection.execute("""
            CREATE TRIGGER reject_save_audit BEFORE INSERT ON audit_logs
            WHEN NEW.action = 'private_journal_entry_saved'
            BEGIN SELECT RAISE(ABORT, 'audit unavailable'); END
        """)
        connection.commit()
        connection.close()

        before = self.rows()
        self.assertFalse(self.save("must not persist"))
        self.assertEqual(self.rows(), before)

    def test_delete_commits_entry_removal_and_audit_together(self):
        self.assertTrue(self.delete("entry-a"))
        entries, audits = self.rows()
        self.assertNotIn(("entry-a", "user-a", "ciphertext"), entries)
        self.assertIn(("user-a", "private_journal_entry_deleted"), audits)

    def test_delete_audit_failure_rolls_back_removal(self):
        connection = sqlite3.connect(self.path)
        connection.execute("""
            CREATE TRIGGER reject_delete_audit BEFORE INSERT ON audit_logs
            WHEN NEW.action = 'private_journal_entry_deleted'
            BEGIN SELECT RAISE(ABORT, 'audit unavailable'); END
        """)
        connection.commit()
        connection.close()

        before = self.rows()
        self.assertFalse(self.delete("entry-a"))
        self.assertEqual(self.rows(), before)

    def test_delete_cannot_remove_another_users_entry(self):
        before = self.rows()
        self.assertFalse(self.delete("entry-b"))
        self.assertEqual(self.rows(), before)

    def test_unlocked_flag_without_key_fails_closed(self):
        del self.state["private_master_key"]
        self.assertFalse(self.active())
        self.assertFalse(self.state["private_unlocked"])
        self.assertIsNone(self.state["private_last_activity"])

    def test_idle_timeout_clears_key_and_unlock_state(self):
        self.state["private_last_activity"] = datetime.now() - timedelta(minutes=11)
        self.assertFalse(self.active(timeout_minutes=10))
        self.assertFalse(self.state["private_unlocked"])
        self.assertNotIn("private_master_key", self.state)


if __name__ == "__main__":
    unittest.main()
