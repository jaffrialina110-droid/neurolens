import hashlib
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path

from modules.login_rate_limit import (
    LoginRateLimitError,
    clear_login_failures,
    login_lockout_state,
    record_login_failure,
)


class LoginRateLimitTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.path = str(Path(self.temp_dir.name) / "login.sqlite3")
        with sqlite3.connect(self.path) as connection:
            connection.execute("""
                CREATE TABLE login_rate_limits (
                    identifier_digest TEXT PRIMARY KEY,
                    failed_attempts INTEGER NOT NULL,
                    locked_until REAL,
                    updated_at REAL NOT NULL
                )
            """)

    def tearDown(self):
        self.temp_dir.cleanup()

    def connect(self):
        return sqlite3.connect(self.path, timeout=10)

    def test_fifth_failure_starts_persistent_fifteen_minute_lockout(self):
        for now in range(100, 104):
            state = record_login_failure(self.connect, "sample@example.test", now)
            self.assertFalse(state["locked"])
        state = record_login_failure(self.connect, "sample@example.test", 104)
        self.assertTrue(state["locked"])
        self.assertEqual(state["failed_attempts"], 5)
        self.assertEqual(state["locked_until"], 1004)
        self.assertTrue(login_lockout_state(
            self.connect, "SAMPLE@example.test", 200
        )["locked"])

    def test_attempt_during_active_lockout_does_not_extend_lockout(self):
        for now in range(5):
            state = record_login_failure(self.connect, "sample", now, 5, 60)
        repeated = record_login_failure(self.connect, "sample", 20, 5, 60)
        self.assertEqual(repeated, state)
        self.assertEqual(repeated["locked_until"], 64)

    def test_expired_lockout_starts_a_fresh_failure_window(self):
        for now in range(5):
            state = record_login_failure(self.connect, "sample", now, 5, 60)
        self.assertEqual(state["locked_until"], 64)
        renewed = record_login_failure(self.connect, "sample", 64, 5, 60)
        self.assertEqual(renewed["failed_attempts"], 1)
        self.assertFalse(renewed["locked"])
        self.assertIsNone(renewed["locked_until"])

    def test_success_clears_only_matching_identifier(self):
        record_login_failure(self.connect, "one", 1)
        record_login_failure(self.connect, "two", 1)
        self.assertTrue(clear_login_failures(self.connect, "ONE"))
        self.assertEqual(login_lockout_state(self.connect, "one", 2)["failed_attempts"], 0)
        self.assertEqual(login_lockout_state(self.connect, "two", 2)["failed_attempts"], 1)

    def test_raw_identifier_is_not_stored(self):
        record_login_failure(self.connect, "private.person@example.test", 1)
        with sqlite3.connect(self.path) as connection:
            row = connection.execute(
                "SELECT identifier_digest FROM login_rate_limits"
            ).fetchone()
        self.assertEqual(len(row[0]), 64)
        self.assertEqual(
            row[0],
            hashlib.sha256(b"private.person@example.test").hexdigest(),
        )
        self.assertNotIn("private.person@example.test", row[0])

    def test_concurrent_failures_are_serialized_without_lost_updates(self):
        barrier = threading.Barrier(8)
        errors = []

        def fail(index):
            try:
                barrier.wait()
                record_login_failure(
                    self.connect, "parallel-user", 100 + index, 20, 60
                )
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=fail, args=(i,)) for i in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=10)

        self.assertEqual(errors, [])
        state = login_lockout_state(self.connect, "parallel-user", 200)
        self.assertEqual(state["failed_attempts"], 8)

    def test_malformed_inputs_and_policy_fail_closed(self):
        for identifier in (None, "", " padded "):
            with self.subTest(identifier=identifier):
                with self.assertRaises(ValueError):
                    login_lockout_state(self.connect, identifier, 1)
        with self.assertRaises(ValueError):
            record_login_failure(self.connect, "sample", 1, True, 60)
        with self.assertRaises(ValueError):
            record_login_failure(self.connect, "sample", 1, 5, float("nan"))

    def test_missing_table_fails_closed(self):
        with self.assertRaises(LoginRateLimitError):
            login_lockout_state(lambda: sqlite3.connect(":memory:"), "sample", 1)


if __name__ == "__main__":
    unittest.main()
