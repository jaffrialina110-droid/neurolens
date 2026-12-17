"""Runtime tests for the legacy app's actual private-vault PIN attempt gate.

The production function is extracted from app.py and exercised against a
separate temporary SQLite database. No live app database is opened.
"""
import ast
import os
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

from modules.legacy_private_session import valid_private_pin


ROOT = Path(__file__).resolve().parents[1]
APP_SOURCE = (ROOT / "app.py").read_text(encoding="utf-8")


def extract_pin_attempt_function():
    tree = ast.parse(APP_SOURCE, filename="app.py")
    node = next(
        (
            item for item in tree.body
            if isinstance(item, ast.FunctionDef)
            and item.name == "verify_private_vault_pin_attempt"
        ),
        None,
    )
    if node is None:
        raise AssertionError("Missing production PIN attempt function")
    module = ast.Module(body=[node], type_ignores=[])
    ast.fix_missing_locations(module)
    return compile(module, "app.py", "exec")


class LegacyVaultPinAttemptRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database = os.path.join(self.temp_dir.name, "vault-attempts.sqlite3")
        self.now = datetime(2026, 12, 9, 10, 0, 0)
        self.verifier_calls = []

        def get_local_db():
            connection = sqlite3.connect(self.database, timeout=15)
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("PRAGMA busy_timeout = 15000")
            return connection

        def verify_secret(pin, salt, expected_hash):
            self.verifier_calls.append((pin, salt, expected_hash))
            return pin == expected_hash and salt == "synthetic-salt"

        self.get_local_db = get_local_db
        self.namespace = {
            "get_local_db": get_local_db,
            "verify_secret": verify_secret,
            "valid_private_pin": valid_private_pin,
            "datetime": datetime,
            "timedelta": timedelta,
            "sqlite3": sqlite3,
        }
        connection = get_local_db()
        connection.executescript("""
            CREATE TABLE users (
                id TEXT PRIMARY KEY
            );
            CREATE TABLE journal_vault (
                user_id TEXT PRIMARY KEY REFERENCES users(id),
                pin_salt TEXT NOT NULL,
                pin_hash TEXT NOT NULL
            );
            CREATE TABLE private_vault_lockouts (
                user_id TEXT PRIMARY KEY REFERENCES users(id),
                failed_attempts INTEGER NOT NULL DEFAULT 0,
                locked_until TEXT,
                updated_at TEXT NOT NULL
            );
            INSERT INTO users(id) VALUES ('account-A'), ('account-B');
            INSERT INTO journal_vault(user_id, pin_salt, pin_hash)
                VALUES ('account-A', 'synthetic-salt', '482691'),
                       ('account-B', 'synthetic-salt', '135790');
        """)
        connection.commit()
        connection.close()
        exec(extract_pin_attempt_function(), self.namespace)

    def tearDown(self):
        self.temp_dir.cleanup()

    def attempt(self, user_id="account-A", pin="000000", now=None):
        return self.namespace["verify_private_vault_pin_attempt"](
            user_id, pin, now=now or self.now
        )

    def state(self, user_id="account-A"):
        connection = self.get_local_db()
        try:
            row = connection.execute(
                "SELECT failed_attempts, locked_until "
                "FROM private_vault_lockouts WHERE user_id = ?",
                (user_id,),
            ).fetchone()
            return None if row is None else dict(row)
        finally:
            connection.close()

    def test_failed_attempt_persists_across_fresh_database_connections(self):
        self.assertEqual(self.attempt(), ("incorrect", None))
        self.assertEqual(self.state()["failed_attempts"], 1)
        self.assertEqual(self.attempt(), ("incorrect", None))
        self.assertEqual(self.state()["failed_attempts"], 2)

    def test_fifth_failure_locks_account_for_five_minutes(self):
        for _ in range(4):
            self.assertEqual(self.attempt(), ("incorrect", None))
        status, vault = self.attempt()
        self.assertEqual((status, vault), ("locked", None))
        self.assertEqual(self.state()["failed_attempts"], 5)
        self.assertEqual(
            datetime.fromisoformat(self.state()["locked_until"]),
            self.now + timedelta(minutes=5),
        )

    def test_active_lockout_blocks_even_a_correct_pin_without_verifying_it(self):
        for _ in range(5):
            self.attempt()
        calls_before = len(self.verifier_calls)
        result = self.attempt(pin="482691", now=self.now + timedelta(minutes=1))
        self.assertEqual(result, ("locked", None))
        self.assertEqual(len(self.verifier_calls), calls_before)

    def test_correct_pin_is_allowed_at_exact_lockout_deadline_and_resets_state(self):
        for _ in range(5):
            self.attempt()
        result = self.attempt(
            pin="482691", now=self.now + timedelta(minutes=5)
        )
        self.assertEqual(result[0], "verified")
        self.assertEqual(result[1]["user_id"], "account-A")
        self.assertIsNone(self.state())

    def test_successful_pin_clears_prior_failures_before_lockout(self):
        self.attempt()
        self.attempt()
        result = self.attempt(pin="482691")
        self.assertEqual(result[0], "verified")
        self.assertIsNone(self.state())

    def test_concurrent_wrong_pins_cannot_pass_fifth_failure(self):
        with ThreadPoolExecutor(max_workers=10) as pool:
            results = list(pool.map(lambda _: self.attempt(), range(10)))
        self.assertEqual(self.state()["failed_attempts"], 5)
        self.assertEqual(
            datetime.fromisoformat(self.state()["locked_until"]),
            self.now + timedelta(minutes=5),
        )
        self.assertEqual(sum(status == "incorrect" for status, _ in results), 4)
        self.assertEqual(sum(status == "locked" for status, _ in results), 6)
        self.assertEqual(sum(status == "verified" for status, _ in results), 0)

    def test_attempt_counters_are_isolated_by_account(self):
        self.attempt(user_id="account-A")
        self.attempt(user_id="account-B", pin="000000")
        self.assertEqual(self.state("account-A")["failed_attempts"], 1)
        self.assertEqual(self.state("account-B")["failed_attempts"], 1)

    def test_missing_vault_does_not_create_lockout_state(self):
        result = self.attempt(user_id="account-without-vault")
        self.assertEqual(result, ("missing", None))
        self.assertIsNone(self.state("account-without-vault"))

    def test_malformed_pin_is_rejected_and_recorded_as_failure(self):
        result = self.attempt(pin="１２３４５６")
        self.assertEqual(result, ("incorrect", None))
        self.assertEqual(self.state()["failed_attempts"], 1)

    def test_corrupt_persisted_attempt_count_fails_closed(self):
        connection = self.get_local_db()
        connection.execute(
            "INSERT INTO private_vault_lockouts "
            "(user_id, failed_attempts, locked_until, updated_at) "
            "VALUES (?, ?, ?, ?)",
            ("account-A", -1, None, self.now.isoformat()),
        )
        connection.commit()
        connection.close()
        self.assertEqual(self.attempt(pin="482691"), ("error", None))
        self.assertEqual(len(self.verifier_calls), 0)

    def test_malformed_lockout_timestamp_fails_closed(self):
        connection = self.get_local_db()
        connection.execute(
            "INSERT INTO private_vault_lockouts "
            "(user_id, failed_attempts, locked_until, updated_at) "
            "VALUES (?, ?, ?, ?)",
            ("account-A", 4, "not-a-timestamp", self.now.isoformat()),
        )
        connection.commit()
        connection.close()
        self.assertEqual(self.attempt(pin="482691"), ("error", None))
        self.assertEqual(len(self.verifier_calls), 0)

    def test_invalid_account_identifier_is_rejected_before_database_access(self):
        for user_id in ("", " account-A", "account A", 12, True):
            with self.subTest(user_id=user_id):
                self.assertEqual(self.attempt(user_id=user_id), ("error", None))


    def test_locking_account_a_does_not_block_account_b_correct_pin(self):
        for _ in range(4):
            self.assertEqual(self.attempt(user_id="account-A"), ("incorrect", None))
        self.assertEqual(self.attempt(user_id="account-A"), ("locked", None))
        self.assertEqual(self.state("account-A")["failed_attempts"], 5)

        result = self.attempt(user_id="account-B", pin="135790")
        self.assertEqual(result[0], "verified")
        self.assertEqual(result[1]["user_id"], "account-B")
        self.assertEqual(self.state("account-A")["failed_attempts"], 5)
        self.assertIsNone(self.state("account-B"))


if __name__ == "__main__":
    unittest.main()
