"""Atomic private-vault creation and audit regression tests."""

import ast
import sqlite3
import tempfile
import unittest
from datetime import datetime
from pathlib import Path


class FakeFernet:
    @staticmethod
    def generate_key():
        return b"generated-master-key"

    def __init__(self, key):
        self.key = key

    def encrypt(self, value):
        return b"wrapped:" + value


class PrivateVaultCreationAtomicityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(app_path.read_text(encoding="utf-8"))
        helper = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "create_private_vault"
        )
        module = ast.Module(body=[helper], type_ignores=[])
        ast.fix_missing_locations(module)
        cls.code = compile(module, str(app_path), "exec")

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.path = Path(self.temp_dir.name) / "vault.sqlite3"
        connection = sqlite3.connect(self.path)
        connection.executescript("""
            CREATE TABLE journal_vault (
                user_id TEXT PRIMARY KEY,
                pin_salt TEXT,
                pin_hash TEXT,
                recovery_salt TEXT,
                recovery_hash TEXT,
                pin_wrapped_key TEXT,
                recovery_wrapped_key TEXT,
                created_at TEXT
            );
            CREATE TABLE audit_logs (
                id TEXT PRIMARY KEY,
                user_id TEXT,
                action TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
        """)
        connection.commit()
        connection.close()

        def connect():
            return sqlite3.connect(self.path)

        self.namespace = {
            "require_login": lambda: True,
            "Fernet": FakeFernet,
            "st": type("StreamlitStub", (), {
                "session_state": type("SessionState", (), {"user_id": "user-a"})()
            })(),
            "db_fetch_one": self.fetch_one,
            "hash_secret": lambda value: ("salt-" + value, "hash-" + value),
            "secrets": __import__("secrets"),
            "derive_encryption_key": lambda value, salt: ("key-" + value).encode(),
            "get_local_db": connect,
            "sqlite3": sqlite3,
            "datetime": datetime,
        }
        exec(self.code, self.namespace)
        self.create = self.namespace["create_private_vault"]

    def tearDown(self):
        self.temp_dir.cleanup()

    def fetch_one(self, query, params):
        connection = sqlite3.connect(self.path)
        try:
            row = connection.execute(query, params).fetchone()
            return {"user_id": row[0]} if row else None
        finally:
            connection.close()

    def state(self):
        connection = sqlite3.connect(self.path)
        try:
            vaults = connection.execute(
                "SELECT user_id FROM journal_vault"
            ).fetchall()
            audits = connection.execute(
                "SELECT user_id, action FROM audit_logs"
            ).fetchall()
            return vaults, audits
        finally:
            connection.close()

    def test_vault_and_audit_commit_together(self):
        success, message, recovery_code = self.create("123456")
        self.assertTrue(success, message)
        self.assertTrue(recovery_code)
        self.assertEqual(
            self.state(),
            (
                [("user-a",)],
                [("user-a", "private_vault_created")],
            ),
        )

    def test_audit_failure_rolls_back_vault_creation(self):
        connection = sqlite3.connect(self.path)
        connection.execute("""
            CREATE TRIGGER reject_vault_audit BEFORE INSERT ON audit_logs
            BEGIN SELECT RAISE(ABORT, 'audit unavailable'); END
        """)
        connection.commit()
        connection.close()

        success, message, recovery_code = self.create("123456")
        self.assertFalse(success)
        self.assertIsNone(recovery_code)
        self.assertEqual(
            message,
            "Private journal could not be created safely.",
        )
        self.assertEqual(self.state(), ([], []))

    def test_invalid_pin_does_not_write_vault_or_audit(self):
        success, _, recovery_code = self.create("123")
        self.assertFalse(success)
        self.assertIsNone(recovery_code)
        self.assertEqual(self.state(), ([], []))

    def test_existing_vault_is_not_replaced(self):
        self.assertTrue(self.create("123456")[0])
        before = self.state()
        success, _, recovery_code = self.create("654321")
        self.assertFalse(success)
        self.assertIsNone(recovery_code)
        self.assertEqual(self.state(), before)


if __name__ == "__main__":
    unittest.main()
