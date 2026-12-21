"""Runtime tests for atomic private-vault recovery credential rotation."""

import ast
from datetime import datetime
import secrets
import sqlite3
import tempfile
import unittest
from pathlib import Path


class PrivateVaultRecoveryTransactionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(app_path.read_text(encoding="utf-8"))
        helper = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "rotate_private_vault_credentials"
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
                pin_wrapped_key TEXT,
                recovery_salt TEXT,
                recovery_hash TEXT,
                recovery_wrapped_key TEXT
            );
            INSERT INTO journal_vault VALUES
                ('user-a', 'old-pin-salt', 'old-pin-hash', 'old-pin-key',
                 'old-recovery-salt', 'old-recovery-hash', 'old-recovery-key');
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

        namespace = {
            "get_local_db": connect,
            "sqlite3": sqlite3,
            "secrets": secrets,
            "datetime": datetime,
        }
        exec(self.code, namespace)
        self.rotate = namespace["rotate_private_vault_credentials"]

    def tearDown(self):
        self.temp_dir.cleanup()

    def invoke(self):
        return self.rotate(
            "user-a",
            "new-pin-salt",
            "new-pin-hash",
            "new-pin-key",
            "new-recovery-salt",
            "new-recovery-hash",
            "new-recovery-key",
        )

    def read_state(self):
        connection = sqlite3.connect(self.path)
        try:
            vault = connection.execute(
                "SELECT pin_salt, pin_hash, pin_wrapped_key, "
                "recovery_salt, recovery_hash, recovery_wrapped_key "
                "FROM journal_vault WHERE user_id = 'user-a'"
            ).fetchone()
            audits = connection.execute(
                "SELECT user_id, action FROM audit_logs"
            ).fetchall()
            return vault, audits
        finally:
            connection.close()

    def test_credentials_and_audit_commit_together(self):
        self.assertTrue(self.invoke())
        vault, audits = self.read_state()
        self.assertEqual(
            vault,
            (
                "new-pin-salt", "new-pin-hash", "new-pin-key",
                "new-recovery-salt", "new-recovery-hash", "new-recovery-key",
            ),
        )
        self.assertEqual(audits, [("user-a", "private_vault_pin_recovered")])

    def test_audit_failure_rolls_back_credential_rotation(self):
        connection = sqlite3.connect(self.path)
        connection.execute("""
            CREATE TRIGGER reject_vault_audit BEFORE INSERT ON audit_logs
            BEGIN SELECT RAISE(ABORT, 'audit unavailable'); END
        """)
        connection.commit()
        connection.close()

        self.assertFalse(self.invoke())
        vault, audits = self.read_state()
        self.assertEqual(
            vault,
            (
                "old-pin-salt", "old-pin-hash", "old-pin-key",
                "old-recovery-salt", "old-recovery-hash", "old-recovery-key",
            ),
        )
        self.assertEqual(audits, [])

    def test_missing_vault_row_is_not_reported_as_success(self):
        connection = sqlite3.connect(self.path)
        connection.execute("DELETE FROM journal_vault WHERE user_id = 'user-a'")
        connection.commit()
        connection.close()

        self.assertFalse(self.invoke())
        self.assertEqual(self.read_state(), (None, []))


if __name__ == "__main__":
    unittest.main()
