"""Composition tests for isolated Private Vault security primitives.

These tests exercise the intended server-side sequence without importing or
changing the legacy Streamlit application. They use only a disposable database.
"""
import os
import sqlite3
import tempfile
import unittest

from modules.private_lock import hash_pin
from modules.auth_session_guard import new_auth_session_id
from modules.private_lock_session import (
    locked_private_session,
    unlock_private_session,
    validate_private_session,
)
from modules.private_lock_store import SqlitePrivateLockAttemptStore


class PrivateVaultSecurityFlowTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database = os.path.join(self.temp_dir.name, "staging-test.sqlite3")

        def connection_factory():
            return sqlite3.connect(self.database, timeout=10)

        self.connection_factory = connection_factory
        self.store = SqlitePrivateLockAttemptStore(connection_factory)
        self.store.initialize_schema()
        self.user_id = 71
        self.auth_session_id = "trusted-auth-session-71"
        self.pin_hash = hash_pin("482691")

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_failed_pin_attempt_survives_a_fresh_store_instance(self):
        first = self.store.verify_and_record_attempt(
            self.user_id, "000000", self.pin_hash, now=100,
        )
        second_store = SqlitePrivateLockAttemptStore(self.connection_factory)
        state = second_store.get_state(self.user_id)
        self.assertFalse(first["verified"])
        self.assertEqual(state["failed_attempts"], 1)

    def test_lockout_blocks_correct_pin_until_deadline(self):
        for moment in (100, 101, 102, 103, 104):
            self.store.verify_and_record_attempt(
                self.user_id, "000000", self.pin_hash,
                now=moment, max_attempts=5, lockout_seconds=60,
            )
        blocked = self.store.verify_and_record_attempt(
            self.user_id, "482691", self.pin_hash,
            now=120, max_attempts=5, lockout_seconds=60,
        )
        self.assertFalse(blocked["verified"])
        self.assertTrue(blocked["locked"])
        allowed = self.store.verify_and_record_attempt(
            self.user_id, "482691", self.pin_hash,
            now=164, max_attempts=5, lockout_seconds=60,
        )
        self.assertTrue(allowed["verified"])
        self.assertEqual(allowed["failed_attempts"], 0)

    def test_successful_pin_resets_persisted_failed_attempts(self):
        for moment in (100, 101, 102):
            self.store.verify_and_record_attempt(
                self.user_id, "000000", self.pin_hash, now=moment,
                max_attempts=5, lockout_seconds=60,
            )
        result = self.store.verify_and_record_attempt(
            self.user_id, "482691", self.pin_hash, now=103,
            max_attempts=5, lockout_seconds=60,
        )
        state = self.store.get_state(self.user_id)
        self.assertTrue(result["verified"])
        self.assertEqual(state, {"failed_attempts": 0, "locked_until": 0.0})

    def test_concurrent_wrong_pins_cannot_exceed_lockout_threshold(self):
        from concurrent.futures import ThreadPoolExecutor

        def attempt(moment):
            return SqlitePrivateLockAttemptStore(
                self.connection_factory
            ).verify_and_record_attempt(
                self.user_id, "000000", self.pin_hash, now=200,
                max_attempts=5, lockout_seconds=60,
            )

        with ThreadPoolExecutor(max_workers=10) as executor:
            results = list(executor.map(attempt, range(10)))

        state = self.store.get_state(self.user_id)
        self.assertEqual(state["failed_attempts"], 5)
        self.assertEqual(state["locked_until"], 260.0)
        self.assertEqual(sum(result["verified"] for result in results), 0)
        self.assertEqual(sum(result["locked"] for result in results), 6)

    def test_record_attempt_cannot_clear_or_extend_an_active_lockout(self):
        for moment in (100, 101, 102, 103, 104):
            self.store.verify_and_record_attempt(
                self.user_id, "000000", self.pin_hash,
                now=moment, max_attempts=5, lockout_seconds=60,
            )

        blocked_success = self.store.record_attempt(
            self.user_id, success=True, now=120,
            max_attempts=5, lockout_seconds=60,
        )
        blocked_failure = self.store.record_attempt(
            self.user_id, success=False, now=121,
            max_attempts=5, lockout_seconds=60,
        )

        expected = {"failed_attempts": 5, "locked_until": 164.0}
        self.assertEqual(blocked_success, expected)
        self.assertEqual(blocked_failure, expected)
        self.assertEqual(self.store.get_state(self.user_id), expected)

    def test_record_attempt_success_resets_failures_after_lockout_expires(self):
        for moment in (100, 101, 102):
            self.store.verify_and_record_attempt(
                self.user_id, "000000", self.pin_hash, now=moment,
            )

        result = self.store.record_attempt(
            self.user_id, success=True, now=103,
        )

        self.assertEqual(result, {"failed_attempts": 0, "locked_until": 0.0})
        self.assertEqual(self.store.get_state(self.user_id), result)

    def test_successful_pin_can_create_account_and_auth_session_bound_record(self):
        result = self.store.verify_and_record_attempt(
            self.user_id, "482691", self.pin_hash, now=100,
        )
        self.assertTrue(result["verified"])
        record = unlock_private_session(
            self.user_id, self.auth_session_id, now=100,
        )
        valid, refreshed = validate_private_session(
            record,
            user_id=self.user_id,
            auth_session_id=self.auth_session_id,
            now=110,
        )
        self.assertTrue(valid)
        self.assertEqual(refreshed["user_id"], self.user_id)

    def test_account_switch_invalidates_unlocked_session(self):
        record = unlock_private_session(
            self.user_id, self.auth_session_id, now=100,
        )
        valid, locked = validate_private_session(
            record,
            user_id=self.user_id + 1,
            auth_session_id="different-auth-session",
            now=110,
        )
        self.assertFalse(valid)
        self.assertEqual(locked, locked_private_session())

    def test_auth_session_rotation_invalidates_unlocked_session(self):
        record = unlock_private_session(
            self.user_id, self.auth_session_id, now=100,
        )
        valid, locked = validate_private_session(
            record,
            user_id=self.user_id,
            auth_session_id="rotated-auth-session",
            now=110,
        )
        self.assertFalse(valid)
        self.assertEqual(locked, locked_private_session())

    def test_generated_login_session_rotation_invalidates_private_unlock(self):
        first_login_session = new_auth_session_id()
        second_login_session = new_auth_session_id()
        self.assertNotEqual(first_login_session, second_login_session)

        record = unlock_private_session(
            self.user_id, first_login_session, now=100,
        )
        valid, locked = validate_private_session(
            record,
            user_id=self.user_id,
            auth_session_id=second_login_session,
            now=110,
        )
        self.assertFalse(valid)
        self.assertEqual(locked, locked_private_session())

    def test_logout_invalidates_private_unlock_when_session_reference_is_absent(self):
        record = unlock_private_session(
            self.user_id, new_auth_session_id(), now=100,
        )
        valid, locked = validate_private_session(
            record,
            user_id=self.user_id,
            auth_session_id="",
            now=110,
        )
        self.assertFalse(valid)
        self.assertEqual(locked, locked_private_session())

    def test_timeout_invalidates_unlocked_session(self):
        record = unlock_private_session(
            self.user_id, self.auth_session_id, now=100,
        )
        valid, locked = validate_private_session(
            record,
            user_id=self.user_id,
            auth_session_id=self.auth_session_id,
            now=1000,
            timeout_seconds=900,
        )
        self.assertFalse(valid)
        self.assertEqual(locked, locked_private_session())


if __name__ == "__main__":
    unittest.main()
