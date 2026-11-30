import os
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor

from modules.private_lock import PrivateLockError, hash_pin
from modules.legacy_private_lock_store import (
    LegacyPrivateLockStoreError,
    SqliteLegacyPrivateLockAttemptStore,
)


class SqliteLegacyPrivateLockAttemptStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.temp_dir.name, "legacy-attempts.sqlite3")

        def connect():
            return sqlite3.connect(self.path, timeout=10)

        self.factory = connect
        self.store = SqliteLegacyPrivateLockAttemptStore(connect)
        self.store.initialize_schema()
        self.user_id = "legacy-user-uuid-123"
        self.encoded = hash_pin("482691")

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_connection_factory_must_be_callable(self):
        for factory in (None, "not-a-factory", 42):
            with self.subTest(factory=repr(factory)):
                with self.assertRaises(LegacyPrivateLockStoreError):
                    SqliteLegacyPrivateLockAttemptStore(factory)

    def test_connection_factory_failure_is_wrapped_without_leaking_details(self):
        def broken_factory():
            raise RuntimeError("sensitive database path")

        store = SqliteLegacyPrivateLockAttemptStore(broken_factory)
        with self.assertRaises(LegacyPrivateLockStoreError) as raised:
            store.get_state(self.user_id)
        self.assertEqual(
            str(raised.exception),
            "Could not open trusted attempt storage.",
        )
        self.assertNotIn("sensitive database path", str(raised.exception))

    def test_non_sqlite_connection_is_rejected_and_closed(self):
        class FakeConnection:
            def __init__(self):
                self.closed = False

            def close(self):
                self.closed = True

        fake = FakeConnection()
        store = SqliteLegacyPrivateLockAttemptStore(lambda: fake)
        with self.assertRaises(LegacyPrivateLockStoreError):
            store.get_state(self.user_id)
        self.assertTrue(fake.closed)

    def test_closed_sqlite_connection_is_rejected(self):
        connection = sqlite3.connect(":memory:")
        connection.close()
        store = SqliteLegacyPrivateLockAttemptStore(lambda: connection)
        with self.assertRaises(LegacyPrivateLockStoreError):
            store.get_state(self.user_id)

    def test_string_account_id_persists_across_fresh_store_instances(self):
        result = self.store.verify_and_record_attempt(
            self.user_id, "000000", self.encoded, now=100,
        )
        fresh = SqliteLegacyPrivateLockAttemptStore(self.factory)
        self.assertFalse(result["verified"])
        self.assertEqual(fresh.get_state(self.user_id)["failed_attempts"], 1)

    def test_legacy_split_hash_verifier_runs_atomically(self):
        import hashlib
        import hmac
        salt = bytes.fromhex("00112233445566778899aabbccddeeff")
        pin_hash = hashlib.pbkdf2_hmac(
            "sha256", b"482691", salt, 310000
        ).hex()

        def legacy_verify(pin, salt_hex, expected_hex):
            try:
                actual = hashlib.pbkdf2_hmac(
                    "sha256", pin.encode("utf-8"), bytes.fromhex(salt_hex), 310000
                ).hex()
                return hmac.compare_digest(actual, expected_hex)
            except (TypeError, ValueError, UnicodeError):
                return False

        wrong = self.store.verify_legacy_and_record_attempt(
            self.user_id, "000000", salt.hex(), pin_hash, legacy_verify, now=200
        )
        self.assertFalse(wrong["verified"])
        self.assertEqual(wrong["failed_attempts"], 1)
        correct = self.store.verify_legacy_and_record_attempt(
            self.user_id, "482691", salt.hex(), pin_hash, legacy_verify, now=201
        )
        self.assertTrue(correct["verified"])
        self.assertEqual(correct["failed_attempts"], 0)

        # PIN/hash material is passed to the verifier only in memory.
        # Persistent attempt state must contain counters, never secrets.
        connection = sqlite3.connect(self.path)
        try:
            columns = {
                row[1] for row in connection.execute(
                    "PRAGMA table_info(legacy_private_lock_attempts)"
                )
            }
            stored_rows = connection.execute(
                "SELECT * FROM legacy_private_lock_attempts"
            ).fetchall()
        finally:
            connection.close()
        self.assertEqual(columns, {"user_id", "failed_attempts", "locked_until"})
        self.assertEqual(len(stored_rows), 1)
        self.assertEqual(stored_rows[0][0], self.user_id)
        self.assertEqual(stored_rows[0][1], 0)
        self.assertEqual(stored_rows[0][2], 0.0)
        self.assertNotIn("482691", repr(stored_rows))
        self.assertNotIn(pin_hash, repr(stored_rows))
        self.assertNotIn(salt.hex(), repr(stored_rows))

    def test_legacy_verifier_exception_rolls_back_attempt(self):
        def broken_verifier(*args):
            raise RuntimeError("private diagnostic")

        with self.assertRaises(LegacyPrivateLockStoreError):
            self.store.verify_legacy_and_record_attempt(
                self.user_id, "482691", "00", "hash", broken_verifier, now=300
            )
        self.assertEqual(self.store.get_state(self.user_id)["failed_attempts"], 0)

    def test_legacy_verifier_must_return_exact_boolean(self):
        with self.assertRaises(LegacyPrivateLockStoreError):
            self.store.verify_legacy_and_record_attempt(
                self.user_id, "482691", "00", "hash", lambda *args: 1, now=300
            )
        self.assertEqual(self.store.get_state(self.user_id)["failed_attempts"], 0)

    def test_legacy_lockout_does_not_call_pin_verifier(self):
        for moment in range(100, 105):
            self.store.verify_legacy_and_record_attempt(
                self.user_id, "000000", "00", "hash", lambda *args: False,
                now=moment, max_attempts=5, lockout_seconds=60,
            )
        calls = []
        def should_not_run(*args):
            calls.append(args)
            return True
        blocked = self.store.verify_legacy_and_record_attempt(
            self.user_id, "482691", "00", "hash", should_not_run,
            now=120, max_attempts=5, lockout_seconds=60,
        )
        self.assertTrue(blocked["locked"])
        self.assertEqual(calls, [])

    def test_parallel_legacy_hash_failures_are_serialized(self):
        def verifier(pin, salt_hex, expected_hash):
            return pin == "482691"
        def attempt(_):
            store = SqliteLegacyPrivateLockAttemptStore(self.factory)
            return store.verify_legacy_and_record_attempt(
                self.user_id, "000000", "00", "hash", verifier,
                now=700, max_attempts=5, lockout_seconds=60,
            )
        with ThreadPoolExecutor(max_workers=10) as pool:
            results = list(pool.map(attempt, range(10)))
        state = self.store.get_state(self.user_id)
        self.assertEqual(state["failed_attempts"], 5)
        self.assertEqual(state["locked_until"], 760.0)
        self.assertEqual(sum(result["locked"] for result in results), 6)

    def test_account_ids_are_isolated(self):
        self.store.verify_and_record_attempt(self.user_id, "000000", self.encoded, now=100)
        self.store.verify_and_record_attempt("another-account", "000000", self.encoded, now=100)
        self.assertEqual(self.store.get_state(self.user_id)["failed_attempts"], 1)
        self.assertEqual(self.store.get_state("another-account")["failed_attempts"], 1)

    def test_lockout_blocks_correct_pin_and_expires_at_exact_deadline(self):
        for moment in range(100, 105):
            self.store.verify_and_record_attempt(
                self.user_id, "000000", self.encoded, now=moment,
                max_attempts=5, lockout_seconds=60,
            )
        blocked = self.store.verify_and_record_attempt(
            self.user_id, "482691", self.encoded, now=120,
            max_attempts=5, lockout_seconds=60,
        )
        self.assertTrue(blocked["locked"])
        self.assertFalse(blocked["verified"])
        allowed = self.store.verify_and_record_attempt(
            self.user_id, "482691", self.encoded, now=164,
            max_attempts=5, lockout_seconds=60,
        )
        self.assertTrue(allowed["verified"])
        self.assertEqual(allowed["failed_attempts"], 0)

    def test_parallel_failures_are_serialized_for_same_string_account(self):
        def attempt(_):
            store = SqliteLegacyPrivateLockAttemptStore(self.factory)
            return store.verify_and_record_attempt(
                self.user_id, "000000", self.encoded, now=500,
                max_attempts=5, lockout_seconds=60,
            )

        with ThreadPoolExecutor(max_workers=10) as pool:
            results = list(pool.map(attempt, range(10)))
        state = self.store.get_state(self.user_id)
        self.assertEqual(state["failed_attempts"], 5)
        self.assertEqual(state["locked_until"], 560.0)
        self.assertEqual(sum(result["locked"] for result in results), 6)

    def test_malformed_or_untrusted_user_ids_are_rejected(self):
        for value in ("", " ", " padded ", 42, True, "x" * 129, "line\nbreak"):
            with self.subTest(value=repr(value)):
                with self.assertRaises(PrivateLockError):
                    self.store.get_state(value)

    def test_schema_is_explicit_and_no_pin_material_is_persisted(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "lazy.sqlite3")
            store = SqliteLegacyPrivateLockAttemptStore(lambda: sqlite3.connect(path))
            self.assertFalse(os.path.exists(path))
            store.initialize_schema()
            store.verify_and_record_attempt("user-a", "000000", self.encoded, now=10)
            connection = sqlite3.connect(path)
            try:
                columns = {row[1] for row in connection.execute(
                    "PRAGMA table_info(legacy_private_lock_attempts)"
                )}
            finally:
                connection.close()
            self.assertEqual(columns, {"user_id", "failed_attempts", "locked_until"})

    def test_schema_rejects_negative_attempts_and_lockout_deadlines(self):
        connection = sqlite3.connect(self.path)
        try:
            invalid_rows = (
                ("negative-attempts", -1, 0),
                ("negative-deadline", 0, -1),
            )
            for row in invalid_rows:
                with self.subTest(row=row):
                    with self.assertRaises(sqlite3.IntegrityError):
                        connection.execute(
                            "INSERT INTO legacy_private_lock_attempts "
                            "(user_id, failed_attempts, locked_until) VALUES (?, ?, ?)",
                            row,
                        )
                    connection.rollback()
        finally:
            connection.close()

    def test_corrupt_persisted_state_fails_closed(self):
        connection = sqlite3.connect(self.path)
        try:
            connection.execute("PRAGMA ignore_check_constraints = ON")
            connection.execute(
                "INSERT INTO legacy_private_lock_attempts VALUES (?, ?, ?)",
                ("corrupt-user", -1, 0),
            )
            connection.commit()
        finally:
            connection.close()
        with self.assertRaises(LegacyPrivateLockStoreError):
            self.store.get_state("corrupt-user")


if __name__ == "__main__":
    unittest.main()
