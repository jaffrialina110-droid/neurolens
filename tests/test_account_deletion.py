"""Tests for non-destructive, account-scoped deletion requests."""
import os
import sqlite3
import tempfile
import unittest
from contextlib import contextmanager

from modules.account_deletion import (
    cancel_account_deletion_request,
    get_account_deletion_request,
    init_account_deletion_tables,
    request_account_deletion,
)
from modules.auth import hash_password


class AccountDeletionRequestTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test.sqlite3")
        with self.connection() as conn:
            conn.execute("""
                CREATE TABLE users (
                    id INTEGER PRIMARY KEY,
                    username TEXT NOT NULL,
                    email TEXT NOT NULL,
                    display_name TEXT NOT NULL,
                    password_hash TEXT NOT NULL
                )
            """)
            conn.executemany(
                "INSERT INTO users(id, username, email, display_name, password_hash) VALUES (?, ?, ?, ?, ?)",
                [
                    (1, "userone", "one@example.test", "User One", hash_password("CorrectHorse1!")),
                    (2, "usertwo", "two@example.test", "User Two", hash_password("CorrectHorse2!")),
                ],
            )
        self.factory = self.connection
        init_account_deletion_tables(self.factory)

    def tearDown(self):
        self.temp_dir.cleanup()

    def connection(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    @contextmanager
    def managed_connection(self):
        conn = self.connection()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def test_context_manager_connection_factory_matches_production_contract(self):
        init_account_deletion_tables(self.managed_connection)
        ok, _ = request_account_deletion(
            1, "CorrectHorse1!", self.managed_connection
        )
        self.assertTrue(ok)
        request = get_account_deletion_request(1, self.managed_connection)
        self.assertEqual(request["status"], "Pending")

    def test_wrong_password_does_not_create_request(self):
        ok, _ = request_account_deletion(1, "wrong-password", self.factory)
        self.assertFalse(ok)
        self.assertIsNone(get_account_deletion_request(1, self.factory))

    def test_valid_password_creates_pending_request_without_deleting_account(self):
        ok, message = request_account_deletion(1, "CorrectHorse1!", self.factory)
        self.assertTrue(ok)
        self.assertIn("have not been deleted", message)
        with self.connection() as conn:
            self.assertIsNotNone(conn.execute("SELECT 1 FROM users WHERE id = 1").fetchone())
        self.assertEqual(get_account_deletion_request(1, self.factory)["status"], "Pending")

    def test_repeated_request_is_idempotent(self):
        request_account_deletion(1, "CorrectHorse1!", self.factory)
        first = get_account_deletion_request(1, self.factory)["request_id"]
        ok, _ = request_account_deletion(1, "CorrectHorse1!", self.factory)
        second = get_account_deletion_request(1, self.factory)["request_id"]
        self.assertTrue(ok)
        self.assertEqual(first, second)

    def test_user_cannot_read_or_cancel_another_users_request(self):
        request_account_deletion(1, "CorrectHorse1!", self.factory)
        self.assertIsNone(get_account_deletion_request(2, self.factory))
        self.assertFalse(cancel_account_deletion_request(2, self.factory))
        self.assertEqual(get_account_deletion_request(1, self.factory)["status"], "Pending")

    def test_requester_can_cancel_own_pending_request(self):
        request_account_deletion(1, "CorrectHorse1!", self.factory)
        self.assertTrue(cancel_account_deletion_request(1, self.factory))
        self.assertEqual(get_account_deletion_request(1, self.factory)["status"], "Cancelled")

    def test_invalid_user_ids_are_rejected_without_database_changes(self):
        for user_id in (0, -1, True, "1", None):
            ok, _ = request_account_deletion(user_id, "CorrectHorse1!", self.factory)
            self.assertFalse(ok)
            self.assertIsNone(get_account_deletion_request(user_id, self.factory))
            self.assertFalse(cancel_account_deletion_request(user_id, self.factory))

    def test_cancellation_is_idempotent(self):
        request_account_deletion(1, "CorrectHorse1!", self.factory)
        self.assertTrue(cancel_account_deletion_request(1, self.factory))
        self.assertFalse(cancel_account_deletion_request(1, self.factory))
        self.assertEqual(get_account_deletion_request(1, self.factory)["status"], "Cancelled")

    def test_completed_request_cannot_be_reopened(self):
        request_account_deletion(1, "CorrectHorse1!", self.factory)
        with self.connection() as conn:
            conn.execute(
                "UPDATE account_deletion_requests SET status = 'Completed' WHERE user_id = ?",
                (1,),
            )
        ok, message = request_account_deletion(1, "CorrectHorse1!", self.factory)
        self.assertFalse(ok)
        self.assertIn("already completed", message)
        self.assertEqual(get_account_deletion_request(1, self.factory)["status"], "Completed")

    def test_pending_request_restricts_accidental_account_deletion(self):
        request_account_deletion(1, "CorrectHorse1!", self.factory)
        with self.connection() as conn:
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute("DELETE FROM users WHERE id = 1")
        with self.connection() as conn:
            self.assertIsNotNone(conn.execute("SELECT 1 FROM users WHERE id = 1").fetchone())


if __name__ == "__main__":
    unittest.main()
