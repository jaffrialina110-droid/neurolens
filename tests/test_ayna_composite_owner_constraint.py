"""Disposable SQLite proof-of-concept for Ayna composite ownership constraints.

This is a schema-behavior test only; it is not a production migration.
"""

import sqlite3
import unittest


class AynaCompositeOwnerConstraintTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.executescript("""
            CREATE TABLE users (
                id TEXT PRIMARY KEY
            );
            CREATE TABLE ai_conversations (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                UNIQUE (id, user_id),
                FOREIGN KEY (user_id) REFERENCES users(id)
            );
            CREATE TABLE ai_messages (
                id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                FOREIGN KEY (conversation_id, user_id)
                    REFERENCES ai_conversations(id, user_id)
            );
            INSERT INTO users VALUES ('user-a'), ('user-b');
            INSERT INTO ai_conversations VALUES ('chat-a', 'user-a');
        """)

    def tearDown(self):
        self.db.close()

    def test_valid_owner_message_is_accepted(self):
        self.db.execute(
            "INSERT INTO ai_messages VALUES (?, ?, ?)",
            ("message-a", "chat-a", "user-a"),
        )
        self.assertEqual(
            self.db.execute("SELECT COUNT(*) FROM ai_messages").fetchone()[0],
            1,
        )

    def test_cross_owner_message_is_rejected_by_database(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute(
                "INSERT INTO ai_messages VALUES (?, ?, ?)",
                ("message-b", "chat-a", "user-b"),
            )

    def test_conversation_with_unknown_user_is_rejected(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute(
                "INSERT INTO ai_conversations VALUES (?, ?)",
                ("chat-orphan", "missing-user"),
            )

    def test_foreign_key_enforcement_is_enabled(self):
        self.assertEqual(self.db.execute("PRAGMA foreign_keys").fetchone()[0], 1)


if __name__ == "__main__":
    unittest.main()
