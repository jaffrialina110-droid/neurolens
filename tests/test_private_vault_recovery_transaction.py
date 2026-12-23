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
            CREATE TABLE journal_vault_attempts (
                user_id TEXT PRIMARY KEY,
                failed_attempts INTEGER NOT NULL DEFAULT 0,
                lock_until REAL
            );
            INSERT INTO journal_vault_attempts VALUES ('user-a', 3, 9999999999);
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
            "old-recovery-hash",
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
            attempts = connection.execute(
                "SELECT failed_attempts, lock_until "
                "FROM journal_vault_attempts WHERE user_id = 'user-a'"
            ).fetchone()
            return vault, audits, attempts
        finally:
            connection.close()

    def test_credentials_and_audit_commit_together(self):
        self.assertTrue(self.invoke())
        vault, audits, attempts = self.read_state()
        self.assertEqual(
            vault,
            (
                "new-pin-salt", "new-pin-hash", "new-pin-key",
                "new-recovery-salt", "new-recovery-hash", "new-recovery-key",
            ),
        )
        self.assertEqual(audits, [("user-a", "private_vault_pin_recovered")])
        self.assertEqual(attempts, (0, None))

    def test_audit_failure_rolls_back_credential_rotation(self):
        connection = sqlite3.connect(self.path)
        connection.execute("""
            CREATE TRIGGER reject_vault_audit BEFORE INSERT ON audit_logs
            BEGIN SELECT RAISE(ABORT, 'audit unavailable'); END
        """)
        connection.commit()
        connection.close()

        self.assertFalse(self.invoke())
        vault, audits, attempts = self.read_state()
        self.assertEqual(
            vault,
            (
                "old-pin-salt", "old-pin-hash", "old-pin-key",
                "old-recovery-salt", "old-recovery-hash", "old-recovery-key",
            ),
        )
        self.assertEqual(audits, [])
        self.assertEqual(attempts, (3, 9999999999))

    def test_missing_vault_row_is_not_reported_as_success(self):
        connection = sqlite3.connect(self.path)
        connection.execute("DELETE FROM journal_vault WHERE user_id = 'user-a'")
        connection.commit()
        connection.close()

        self.assertFalse(self.invoke())
        vault, audits, attempts = self.read_state()
        self.assertIsNone(vault)
        self.assertEqual(audits, [])
        self.assertEqual(attempts, (3, 9999999999))


    def test_missing_attempts_table_rolls_back_credential_rotation(self):
        connection = sqlite3.connect(self.path)
        connection.execute("DROP TABLE journal_vault_attempts")
        connection.commit()
        connection.close()

        self.assertFalse(self.invoke())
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
            self.assertEqual(
                vault,
                (
                    "old-pin-salt", "old-pin-hash", "old-pin-key",
                    "old-recovery-salt", "old-recovery-hash", "old-recovery-key",
                ),
            )
            self.assertEqual(audits, [])
        finally:
            connection.close()



    def test_replayed_recovery_rotation_is_rejected(self):
        self.assertTrue(self.invoke())
        first_state = self.read_state()

        # A second request based on the old recovery hash is stale.
        self.assertFalse(self.invoke())
        second_state = self.read_state()

        self.assertEqual(second_state, first_state)
        self.assertEqual(
            second_state[1],
            [("user-a", "private_vault_pin_recovered")],
        )
        self.assertEqual(second_state[2], (0, None))



if __name__ == "__main__":
    unittest.main()
