"""Tests for non-destructive, account-scoped deletion requests."""
import sqlite3
import unittest

from modules.account_deletion import (
    cancel_account_deletion_request,
    get_account_deletion_request,
    init_account_deletion_tables,
    request_account_deletion,
)
from modules.auth import hash_password


class AccountDeletionRequestTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.execute("""
            CREATE TABLE users (
                id INTEGER PRIMARY KEY,
                username TEXT NOT NULL,
                email TEXT NOT NULL,
                display_name TEXT NOT NULL,
                password_hash TEXT NOT NULL
            )
        """)
        self.conn.executemany(
            "INSERT INTO users(id, username, email, display_name, password_hash) VALUES (?, ?, ?, ?, ?)",
            [
                (1, "userone", "one@example.test", "User One", hash_password("CorrectHorse1!")),
                (2, "usertwo", "two@example.test", "User Two", hash_password("CorrectHorse2!")),
            ],
        )
        self.conn.commit()
        self.factory = lambda: self.conn
        init_account_deletion_tables(self.factory)

    def tearDown(self):
        self.conn.close()

    def test_wrong_password_does_not_create_request(self):
        ok, _ = request_account_deletion(1, "wrong-password", self.factory)
        self.assertFalse(ok)
        self.assertIsNone(get_account_deletion_request(1, self.factory))

    def test_valid_password_creates_pending_request_without_deleting_account(self):
        ok, message = request_account_deletion(1, "CorrectHorse1!", self.factory)
        self.assertTrue(ok)
        self.assertIn("have not been deleted", message)
        self.assertIsNotNone(self.conn.execute("SELECT 1 FROM users WHERE id = 1").fetchone())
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

    def test_pending_request_restricts_accidental_account_deletion(self):
        request_account_deletion(1, "CorrectHorse1!", self.factory)
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute("DELETE FROM users WHERE id = 1")
        self.conn.rollback()
        self.assertIsNotNone(self.conn.execute("SELECT 1 FROM users WHERE id = 1").fetchone())


if __name__ == "__main__":
    unittest.main()
