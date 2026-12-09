"""Fail-closed tests for threshold-level vault lockouts with missing deadlines."""
import ast
import os
import secrets
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from cryptography.fernet import Fernet
from modules.legacy_private_session import valid_private_pin, valid_private_recovery_code

ROOT = Path(__file__).resolve().parents[1]
TREE = ast.parse((ROOT / "app.py").read_text(encoding="utf-8"))


def extract(name, namespace):
    node = next(
        item for item in TREE.body
        if isinstance(item, ast.FunctionDef) and item.name == name
    )
    module = ast.Module(body=[node], type_ignores=[])
    ast.fix_missing_locations(module)
    exec(compile(module, "app.py", "exec"), namespace)
    return namespace[name]


class CorruptVaultLockoutTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.temp.name, "isolated.sqlite3")
        self.now = datetime(2026, 12, 9, 6, 0, 0)
        self.verifications = []

        def connect():
            db = sqlite3.connect(self.path, timeout=10)
            db.row_factory = sqlite3.Row
            return db

        self.connect = connect
        db = connect()
        db.executescript("""
            CREATE TABLE users (
                id TEXT PRIMARY KEY,
                session_generation INTEGER NOT NULL DEFAULT 0
            );
            INSERT INTO users VALUES ('account-A', 7);
            CREATE TABLE journal_vault (
                user_id TEXT PRIMARY KEY,
                pin_salt TEXT NOT NULL,
                pin_hash TEXT NOT NULL,
                recovery_salt TEXT NOT NULL,
                recovery_hash TEXT NOT NULL,
                pin_wrapped_key TEXT NOT NULL,
                recovery_wrapped_key TEXT NOT NULL
            );
            INSERT INTO journal_vault VALUES (
                'account-A', 'pin-salt', 'correct-pin-hash',
                'recovery-salt', 'correct-recovery-hash',
                'wrapped-pin-key', 'wrapped-recovery-key'
            );
            CREATE TABLE private_vault_lockouts (
                user_id TEXT PRIMARY KEY,
                failed_attempts INTEGER NOT NULL,
                locked_until TEXT,
                updated_at TEXT NOT NULL
            );
            INSERT INTO private_vault_lockouts
                VALUES ('account-A', 5, NULL, '2026-12-09T05:59:00');
        """)
        db.commit()
        db.close()

        def verify(value, salt, expected):
            self.verifications.append((value, salt, expected))
            return value == "482691" and expected == "correct-pin-hash" or (
                value == "valid-recovery-code" and expected == "correct-recovery-hash"
            )

        self.base = {
            "get_local_db": connect,
            "verify_secret": verify,
            "valid_private_pin": valid_private_pin,
            "valid_private_recovery_code": valid_private_recovery_code,
            "datetime": datetime,
            "timedelta": timedelta,
            "sqlite3": sqlite3,
            "secrets": secrets,
            "Fernet": Fernet,
            "derive_encryption_key": lambda *_args: Fernet.generate_key(),
            "hash_secret": lambda *_args: ("new-salt", "new-hash"),
        }

    def tearDown(self):
        self.temp.cleanup()

    def test_correct_pin_cannot_bypass_threshold_counter_without_deadline(self):
        fn = extract("verify_private_vault_pin_attempt", dict(self.base))
        self.assertEqual(fn("account-A", "482691", self.now), ("error", None))
        self.assertEqual(self.verifications, [])
        db = self.connect()
        try:
            row = db.execute(
                "SELECT failed_attempts, locked_until FROM private_vault_lockouts WHERE user_id = ?",
                ("account-A",),
            ).fetchone()
            self.assertEqual(tuple(row), (5, None))
        finally:
            db.close()

    def test_valid_recovery_code_cannot_bypass_threshold_counter_without_deadline(self):
        fn = extract("verify_and_recover_private_vault_pin", dict(self.base))
        self.assertEqual(
            fn("account-A", "valid-recovery-code", "935172", self.now),
            "error",
        )
        self.assertEqual(self.verifications, [])
        db = self.connect()
        try:
            vault = db.execute(
                "SELECT pin_hash, recovery_hash FROM journal_vault WHERE user_id = ?",
                ("account-A",),
            ).fetchone()
            generation = db.execute(
                "SELECT session_generation FROM users WHERE id = ?",
                ("account-A",),
            ).fetchone()[0]
            lockout = db.execute(
                "SELECT failed_attempts, locked_until FROM private_vault_lockouts WHERE user_id = ?",
                ("account-A",),
            ).fetchone()
            self.assertEqual(tuple(vault), ("correct-pin-hash", "correct-recovery-hash"))
            self.assertEqual(generation, 7)
            self.assertEqual(tuple(lockout), (5, None))
        finally:
            db.close()


if __name__ == "__main__":
    unittest.main()
