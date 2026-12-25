"""Tests for main-app account deletion request intake."""
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from modules.main_account_deletion import (
    cancel_main_account_deletion, get_main_deletion_request,
    is_main_account_active,
    init_main_account_deletion, request_main_account_deletion,
    record_main_deletion_review, render_owner_deletion_review,
)


class MainAccountDeletionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "main.sqlite3")
        with self.connection() as conn:
            conn.execute("""
                CREATE TABLE users (
                    id TEXT PRIMARY KEY, email TEXT NOT NULL DEFAULT '',
                    password_hash TEXT NOT NULL, password_salt TEXT NOT NULL,
                    active INTEGER NOT NULL DEFAULT 1
                )
            """)
            conn.executemany(
                "INSERT INTO users(id,password_hash,password_salt,active) VALUES(?,?,?,1)",
                [
                    ("user-A","hash-A","salt-A"),
                    ("user-B","hash-B","salt-B"),
                    ("owner-1","owner-hash","owner-salt"),
                ],
            )
        init_main_account_deletion(self.connection)

    def tearDown(self):
        self.tmp.cleanup()

    def connection(self):
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    @staticmethod
    def verifier(password, salt, digest):
        return (password, salt, digest) == ("CorrectPass1!", "salt-A", "hash-A")

    def _set_owner_email(self):
        with self.connection() as conn:
            conn.execute(
                "UPDATE users SET email = ? WHERE id = 'owner-1'",
                ("owner@example.test",),
            )

    def test_valid_request_is_pending_and_does_not_delete_account(self):
        ok, msg = request_main_account_deletion(
            "user-A", "CorrectPass1!", self.connection, self.verifier
        )
        self.assertTrue(ok)
        self.assertIn("NOT been deleted", msg)
        self.assertEqual(get_main_deletion_request("user-A", self.connection)["status"], "Pending")
        with self.connection() as conn:
            self.assertIsNotNone(conn.execute("SELECT 1 FROM users WHERE id='user-A'").fetchone())

    def test_wrong_password_and_inactive_account_are_rejected(self):
        ok, _ = request_main_account_deletion("user-A", "wrong", self.connection, self.verifier)
        self.assertFalse(ok)
        with self.connection() as conn:
            conn.execute("UPDATE users SET active=0 WHERE id='user-A'")
        ok, _ = request_main_account_deletion("user-A", "CorrectPass1!", self.connection, self.verifier)
        self.assertFalse(ok)

    def test_request_is_idempotent(self):
        request_main_account_deletion("user-A", "CorrectPass1!", self.connection, self.verifier)
        first = get_main_deletion_request("user-A", self.connection)["request_id"]
        request_main_account_deletion("user-A", "CorrectPass1!", self.connection, self.verifier)
        self.assertEqual(first, get_main_deletion_request("user-A", self.connection)["request_id"])

    def test_users_cannot_read_or_cancel_other_requests(self):
        request_main_account_deletion("user-A", "CorrectPass1!", self.connection, self.verifier)
        self.assertIsNone(get_main_deletion_request("user-B", self.connection))
        self.assertFalse(cancel_main_account_deletion("user-B", self.connection))
        self.assertEqual(get_main_deletion_request("user-A", self.connection)["status"], "Pending")

    def test_owner_can_cancel_own_pending_request_and_retry(self):
        request_main_account_deletion("user-A", "CorrectPass1!", self.connection, self.verifier)
        self.assertTrue(cancel_main_account_deletion("user-A", self.connection))
        self.assertEqual(get_main_deletion_request("user-A", self.connection)["status"], "Cancelled")
        ok, _ = request_main_account_deletion("user-A", "CorrectPass1!", self.connection, self.verifier)
        self.assertTrue(ok)
        self.assertEqual(get_main_deletion_request("user-A", self.connection)["status"], "Pending")

    def test_cancelled_request_cascades_but_audit_history_is_retained(self):
        ok, _ = request_main_account_deletion(
            "user-A", "CorrectPass1!", self.connection, self.verifier
        )
        self.assertTrue(ok)
        request = get_main_deletion_request("user-A", self.connection)
        self.assertTrue(cancel_main_account_deletion("user-A", self.connection))

        with self.connection() as conn:
            conn.execute("DELETE FROM users WHERE id = 'user-A'")
            self.assertIsNone(conn.execute(
                "SELECT 1 FROM main_account_deletion_requests WHERE request_id = ?",
                (request["request_id"],),
            ).fetchone())
            retained = conn.execute("""
                SELECT action, subject_user_id
                FROM main_account_deletion_audit
                WHERE request_id = ?
                ORDER BY rowid
            """, (request["request_id"],)).fetchall()

        self.assertEqual(
            [(row["action"], row["subject_user_id"]) for row in retained],
            [("request_submitted", "user-A"), ("request_cancelled", "user-A")],
        )

    def test_pending_request_blocks_direct_user_delete(self):
        request_main_account_deletion("user-A", "CorrectPass1!", self.connection, self.verifier)
        with self.connection() as conn:
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute("DELETE FROM users WHERE id='user-A'")
        with self.connection() as conn:
            self.assertIsNotNone(conn.execute("SELECT 1 FROM users WHERE id='user-A'").fetchone())

    def test_owner_review_is_audited_without_approving_deletion(self):
        request_main_account_deletion("user-A", "CorrectPass1!", self.connection, self.verifier)
        request = get_main_deletion_request("user-A", self.connection)
        self.assertFalse(record_main_deletion_review(
            request["request_id"], {"id": "x", "email": "owner@example.test"},
            "owner@example.test", self.connection
        ))
        with self.connection() as conn:
            conn.execute(
                "UPDATE users SET email = ? WHERE id = 'owner-1'",
                ("owner@example.test",),
            )
        self.assertTrue(record_main_deletion_review(
            request["request_id"], {"id": "owner-1", "email": "owner@example.test"},
            "owner@example.test", self.connection
        ))
        self.assertEqual(get_main_deletion_request("user-A", self.connection)["status"], "Pending")

    def test_owner_review_revalidates_and_writes_using_one_connection(self):
        self._set_owner_email()
        request_main_account_deletion(
            "user-A", "CorrectPass1!", self.connection, self.verifier
        )
        request = get_main_deletion_request("user-A", self.connection)
        calls = []

        def counted_connection():
            calls.append(True)
            return self.connection()

        self.assertTrue(record_main_deletion_review(
            request["request_id"],
            {"id": "owner-1", "email": "owner@example.test"},
            "owner@example.test",
            counted_connection,
        ))
        self.assertEqual(len(calls), 1)

    def test_owner_review_requires_active_configured_database_account(self):
        request_main_account_deletion(
            "user-A", "CorrectPass1!", self.connection, self.verifier
        )
        request = get_main_deletion_request("user-A", self.connection)
        owner = {"id": "owner-1", "email": "owner@example.test"}
        self.assertFalse(record_main_deletion_review(
            request["request_id"], owner, "owner@example.test", self.connection
        ))
        with self.connection() as conn:
            conn.execute(
                "UPDATE users SET email = ? WHERE id = 'owner-1'",
                ("owner@example.test",),
            )
            conn.execute("UPDATE users SET active = 0 WHERE id = 'owner-1'")
        self.assertFalse(record_main_deletion_review(
            request["request_id"], owner, "owner@example.test", self.connection
        ))
        with self.connection() as conn:
            conn.execute("UPDATE users SET active = 1 WHERE id = 'owner-1'")
        self.assertTrue(record_main_deletion_review(
            request["request_id"], owner, "owner@example.test", self.connection
        ))

    def test_owner_review_screen_redacts_database_unavailability(self):
        errors = []

        def unavailable_database():
            raise sqlite3.OperationalError("sensitive database detail")

        with patch("modules.main_account_deletion.st.error", side_effect=errors.append):
            render_owner_deletion_review(
                {"id": "owner-1", "email": "owner@example.test"},
                "owner@example.test",
                unavailable_database,
            )

        self.assertEqual(
            errors,
            ["The deletion review is temporarily unavailable. Please try again later."],
        )
        self.assertNotIn("sensitive database detail", errors[0])

    def test_invalid_ids_rejected(self):
        ok, _ = request_main_account_deletion("", "CorrectPass1!", self.connection, self.verifier)
        self.assertFalse(ok)
        self.assertIsNone(get_main_deletion_request("", self.connection))


    def test_cancelled_request_cannot_receive_retention_review(self):
        self._set_owner_email()
        request_main_account_deletion(
            "user-A", "CorrectPass1!", self.connection, self.verifier
        )
        request = get_main_deletion_request("user-A", self.connection)
        self.assertTrue(cancel_main_account_deletion("user-A", self.connection))
        self.assertFalse(record_main_deletion_review(
            request["request_id"],
            {"id": "owner-1", "email": "owner@example.test"},
            "owner@example.test",
            self.connection,
        ))
        self.assertEqual(
            get_main_deletion_request("user-A", self.connection)["status"],
            "Cancelled",
        )

    def test_retention_review_acknowledgement_cannot_be_recorded_twice(self):
        self._set_owner_email()
        request_main_account_deletion(
            "user-A", "CorrectPass1!", self.connection, self.verifier
        )
        request = get_main_deletion_request("user-A", self.connection)
        owner = {"id": "owner-1", "email": "owner@example.test"}
        self.assertTrue(record_main_deletion_review(
            request["request_id"], owner, "owner@example.test", self.connection
        ))
        self.assertFalse(record_main_deletion_review(
            request["request_id"], owner, "owner@example.test", self.connection
        ))
        self.assertEqual(
            get_main_deletion_request("user-A", self.connection)["status"],
            "Pending",
        )


    def test_reopened_request_gets_new_id_and_old_review_stays_separate(self):
        self._set_owner_email()
        owner = {"id": "owner-1", "email": "owner@example.test"}
        request_main_account_deletion(
            "user-A", "CorrectPass1!", self.connection, self.verifier
        )
        first = get_main_deletion_request("user-A", self.connection)
        self.assertTrue(record_main_deletion_review(
            first["request_id"], owner, "owner@example.test", self.connection
        ))
        self.assertTrue(cancel_main_account_deletion("user-A", self.connection))

        ok, _ = request_main_account_deletion(
            "user-A", "CorrectPass1!", self.connection, self.verifier
        )
        self.assertTrue(ok)
        second = get_main_deletion_request("user-A", self.connection)
        self.assertNotEqual(first["request_id"], second["request_id"])
        self.assertEqual(second["status"], "Pending")
        self.assertFalse(record_main_deletion_review(
            first["request_id"], owner, "owner@example.test", self.connection
        ))
        with self.connection() as conn:
            old_review = conn.execute(
                "SELECT request_id FROM main_account_deletion_reviews WHERE request_id = ?",
                (first["request_id"],),
            ).fetchone()
            new_review = conn.execute(
                "SELECT request_id FROM main_account_deletion_reviews WHERE request_id = ?",
                (second["request_id"],),
            ).fetchone()
        self.assertIsNotNone(old_review)
        self.assertIsNone(new_review)


    def test_active_account_revalidation_blocks_inactive_or_missing_users(self):
        self.assertTrue(is_main_account_active("user-A", self.connection))
        with self.connection() as conn:
            conn.execute("UPDATE users SET active = 0 WHERE id = 'user-A'")
        self.assertFalse(is_main_account_active("user-A", self.connection))
        self.assertFalse(is_main_account_active("missing-user", self.connection))
        self.assertFalse(is_main_account_active("", self.connection))

    def test_active_account_revalidation_fails_closed_on_database_errors(self):
        def unavailable_database():
            raise sqlite3.OperationalError("database unavailable")

        self.assertFalse(is_main_account_active("user-A", unavailable_database))

    def test_active_account_revalidation_closes_connection_after_query_error(self):
        class BrokenConnection:
            closed = False

            def execute(self, *_args):
                raise sqlite3.OperationalError("query failed")

            def close(self):
                self.closed = True

        connection = BrokenConnection()
        self.assertFalse(is_main_account_active("user-A", lambda: connection))
        self.assertTrue(connection.closed)


    def test_request_cancel_reopen_and_review_write_distinct_audit_events(self):
        self._set_owner_email()
        owner = {"id": "owner-1", "email": "owner@example.test"}

        ok, _ = request_main_account_deletion(
            "user-A", "CorrectPass1!", self.connection, self.verifier
        )
        self.assertTrue(ok)
        first = get_main_deletion_request("user-A", self.connection)
        self.assertTrue(cancel_main_account_deletion("user-A", self.connection))
        ok, _ = request_main_account_deletion(
            "user-A", "CorrectPass1!", self.connection, self.verifier
        )
        self.assertTrue(ok)
        second = get_main_deletion_request("user-A", self.connection)
        self.assertTrue(record_main_deletion_review(
            second["request_id"], owner, "owner@example.test", self.connection
        ))

        with self.connection() as conn:
            events = conn.execute("""
                SELECT request_id, subject_user_id, actor_user_id, action
                FROM main_account_deletion_audit
                ORDER BY rowid
            """).fetchall()
        self.assertEqual(
            [(row["request_id"], row["action"]) for row in events],
            [
                (first["request_id"], "request_submitted"),
                (first["request_id"], "request_cancelled"),
                (second["request_id"], "request_reopened"),
                (second["request_id"], "retention_review_acknowledged"),
            ],
        )
        self.assertTrue(all(row["subject_user_id"] == "user-A" for row in events))
        self.assertEqual(events[-1]["actor_user_id"], "owner-1")

    def test_failed_password_and_idempotent_calls_do_not_add_audit_events(self):
        ok, _ = request_main_account_deletion(
            "user-A", "wrong", self.connection, self.verifier
        )
        self.assertFalse(ok)
        with self.connection() as conn:
            self.assertEqual(conn.execute(
                "SELECT COUNT(*) FROM main_account_deletion_audit"
            ).fetchone()[0], 0)

        request_main_account_deletion(
            "user-A", "CorrectPass1!", self.connection, self.verifier
        )
        request_main_account_deletion(
            "user-A", "CorrectPass1!", self.connection, self.verifier
        )
        with self.connection() as conn:
            self.assertEqual(conn.execute(
                "SELECT COUNT(*) FROM main_account_deletion_audit"
            ).fetchone()[0], 1)

    def test_failed_cancellation_audit_rolls_back_status_change(self):
        ok, _ = request_main_account_deletion(
            "user-A", "CorrectPass1!", self.connection, self.verifier
        )
        self.assertTrue(ok)
        with self.connection() as conn:
            conn.execute("""
                CREATE TRIGGER fail_deletion_cancel_audit
                BEFORE INSERT ON main_account_deletion_audit
                WHEN NEW.action = 'request_cancelled'
                BEGIN
                    SELECT RAISE(ABORT, 'simulated audit failure');
                END
            """)

        with self.assertRaises(sqlite3.IntegrityError):
            cancel_main_account_deletion("user-A", self.connection)

        self.assertEqual(
            get_main_deletion_request("user-A", self.connection)["status"],
            "Pending",
        )
        with self.connection() as conn:
            events = conn.execute(
                "SELECT action FROM main_account_deletion_audit ORDER BY rowid"
            ).fetchall()
        self.assertEqual([row["action"] for row in events], ["request_submitted"])

    def test_deletion_audit_events_are_append_only(self):
        request_main_account_deletion(
            "user-A", "CorrectPass1!", self.connection, self.verifier
        )
        with self.connection() as conn:
            event_id = conn.execute(
                "SELECT event_id FROM main_account_deletion_audit"
            ).fetchone()["event_id"]
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(
                    "UPDATE main_account_deletion_audit SET action = 'request_cancelled' WHERE event_id = ?",
                    (event_id,),
                )
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(
                    "DELETE FROM main_account_deletion_audit WHERE event_id = ?",
                    (event_id,),
                )

    def test_deletion_review_records_are_immutable(self):
        self._set_owner_email()
        request_main_account_deletion(
            "user-A", "CorrectPass1!", self.connection, self.verifier
        )
        request = get_main_deletion_request("user-A", self.connection)
        owner = {"id": "owner-1", "email": "owner@example.test"}
        self.assertTrue(record_main_deletion_review(
            request["request_id"], owner, "owner@example.test", self.connection
        ))
        with self.connection() as conn:
            review = conn.execute(
                "SELECT review_id FROM main_account_deletion_reviews WHERE request_id = ?",
                (request["request_id"],),
            ).fetchone()
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(
                    "UPDATE main_account_deletion_reviews SET reviewer_email = 'changed@example.test' WHERE review_id = ?",
                    (review["review_id"],),
                )
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(
                    "DELETE FROM main_account_deletion_reviews WHERE review_id = ?",
                    (review["review_id"],),
                )
            retained = conn.execute(
                "SELECT reviewer_email, review_outcome FROM main_account_deletion_reviews WHERE review_id = ?",
                (review["review_id"],),
            ).fetchone()
        self.assertEqual(retained["reviewer_email"], "owner@example.test")
        self.assertEqual(
            retained["review_outcome"],
            "Retention review required; deletion not approved",
        )


if __name__ == "__main__":
    unittest.main()
