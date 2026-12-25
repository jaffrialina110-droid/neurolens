"""Behavioral tests for the read-only Ayna schema migration preflight."""

import sqlite3
import unittest

from modules.ayna_schema_migration import audit_ayna_relationships


class AynaSchemaMigrationPreflightTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.executescript("""
            CREATE TABLE users (id TEXT PRIMARY KEY);
            CREATE TABLE ai_conversations (
                id TEXT PRIMARY KEY, user_id TEXT NOT NULL
            );
            CREATE TABLE ai_messages (
                id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL,
                user_id TEXT NOT NULL
            );
            INSERT INTO users VALUES ('u1'), ('u2');
            INSERT INTO ai_conversations VALUES ('c1', 'u1');
            INSERT INTO ai_messages VALUES ('m1', 'c1', 'u1');
        """)

    def tearDown(self):
        self.connection.close()

    def test_clean_database_is_reported_ready(self):
        result = audit_ayna_relationships(self.connection)
        self.assertEqual(
            {key: result[key] for key in (
                "orphan_conversation_users",
                "orphan_message_conversations",
                "orphan_message_users",
                "message_conversation_owner_mismatches",
            )},
            {
                "orphan_conversation_users": 0,
                "orphan_message_conversations": 0,
                "orphan_message_users": 0,
                "message_conversation_owner_mismatches": 0,
            },
        )
        self.assertTrue(result["ready_for_relationship_migration"])

    def test_detects_message_owner_mismatch(self):
        self.connection.execute(
            "INSERT INTO ai_messages VALUES ('m2', 'c1', 'u2')"
        )
        result = audit_ayna_relationships(self.connection)
        self.assertEqual(result["message_conversation_owner_mismatches"], 1)
        self.assertFalse(result["ready_for_relationship_migration"])

    def test_detects_orphaned_conversation_and_message_references(self):
        self.connection.execute(
            "INSERT INTO ai_conversations VALUES ('c-orphan', 'missing-user')"
        )
        self.connection.execute(
            "INSERT INTO ai_messages VALUES ('m-orphan', 'missing-chat', 'missing-user')"
        )
        result = audit_ayna_relationships(self.connection)
        self.assertEqual(result["orphan_conversation_users"], 1)
        self.assertEqual(result["orphan_message_conversations"], 1)
        self.assertEqual(result["orphan_message_users"], 1)
        self.assertFalse(result["ready_for_relationship_migration"])

    def test_detects_null_message_owner_mismatch(self):
        connection = sqlite3.connect(":memory:")
        try:
            connection.executescript("""
                CREATE TABLE users (id TEXT PRIMARY KEY);
                CREATE TABLE ai_conversations (
                    id TEXT PRIMARY KEY, user_id TEXT
                );
                CREATE TABLE ai_messages (
                    id TEXT PRIMARY KEY,
                    conversation_id TEXT,
                    user_id TEXT
                );
                INSERT INTO users VALUES ('u1');
                INSERT INTO ai_conversations VALUES ('c1', 'u1');
                INSERT INTO ai_messages VALUES ('m-null-owner', 'c1', NULL);
            """)
            result = audit_ayna_relationships(connection)
            self.assertEqual(
                result["message_conversation_owner_mismatches"], 1
            )
            self.assertFalse(result["ready_for_relationship_migration"])
        finally:
            connection.close()

    def test_preflight_does_not_modify_database(self):
        before = self.connection.execute(
            "SELECT id, user_id FROM ai_conversations ORDER BY id"
        ).fetchall()
        audit_ayna_relationships(self.connection)
        after = self.connection.execute(
            "SELECT id, user_id FROM ai_conversations ORDER BY id"
        ).fetchall()
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
