"""Atomicity regression tests for isolated NeuroSocial SQLite services."""

import sqlite3
import unittest

from modules.authenticated_context import from_server_current_user
from modules.legacy_friend_store import (
    FriendStoreError,
    accept_friend_request,
    init_friend_schema,
    send_friend_request,
)
from modules.friend_minigames import (
    create_game_challenge,
    init_friend_game_schema,
)


class NeuroSocialTransactionAtomicityTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.execute(
            """
            CREATE TABLE users (
                id TEXT PRIMARY KEY,
                username TEXT NOT NULL,
                display_name TEXT NOT NULL,
                active INTEGER NOT NULL DEFAULT 1
            )
            """
        )
        self.db.executemany(
            "INSERT INTO users(id, username, display_name, active) VALUES (?, ?, ?, 1)",
            [
                ("account-a", "a", "Account A"),
                ("account-b", "b", "Account B"),
            ],
        )
        self.db.commit()
        init_friend_schema(self.db)
        init_friend_game_schema(self.db)
        self.a = from_server_current_user(lambda: {
            "id": "account-a", "username": "a", "email": "a@example.test",
            "display_name": "Account A", "role": "user",
        })
        self.b = from_server_current_user(lambda: {
            "id": "account-b", "username": "b", "email": "b@example.test",
            "display_name": "Account B", "role": "user",
        })

    def tearDown(self):
        self.db.close()

    def test_friend_request_and_rate_event_roll_back_together(self):
        self.db.execute(
            """
            CREATE TRIGGER reject_friend_request_event
            BEFORE INSERT ON friend_request_events
            BEGIN
                SELECT RAISE(ABORT, 'synthetic event failure');
            END
            """
        )
        self.db.commit()

        with self.assertRaises(FriendStoreError):
            send_friend_request(
                self.db, self.a, "account-b", "atomic-request"
            )

        self.assertEqual(
            self.db.execute(
                "SELECT COUNT(*) FROM friend_requests WHERE id = 'atomic-request'"
            ).fetchone()[0],
            0,
        )
        self.assertEqual(
            self.db.execute(
                "SELECT COUNT(*) FROM friend_request_events WHERE id = 'atomic-request'"
            ).fetchone()[0],
            0,
        )
        self.assertFalse(self.db.in_transaction)

    def test_game_session_insert_failure_leaves_no_partial_session(self):
        send_friend_request(self.db, self.a, "account-b", "friendship-request")
        accept_friend_request(self.db, self.b, "friendship-request")
        self.db.execute(
            """
            CREATE TRIGGER reject_game_session
            BEFORE INSERT ON friend_game_sessions
            BEGIN
                SELECT RAISE(ABORT, 'synthetic game failure');
            END
            """
        )
        self.db.commit()

        with self.assertRaises(sqlite3.IntegrityError):
            create_game_challenge(
                self.db, self.a, "account-b", "memory_sequence"
            )

        self.assertEqual(
            self.db.execute(
                "SELECT COUNT(*) FROM friend_game_sessions"
            ).fetchone()[0],
            0,
        )
        self.assertFalse(self.db.in_transaction)


if __name__ == "__main__":
    unittest.main()
