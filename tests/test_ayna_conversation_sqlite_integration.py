"""SQLite-backed behavioral tests for Ayna conversation persistence helpers."""

import ast
import secrets
import sqlite3
import unittest
from datetime import datetime
from pathlib import Path


class AynaConversationSQLiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(app_path.read_text(encoding="utf-8"))
        wanted = {
            "ayna_user_owns_conversation",
            "ayna_save_message",
            "ayna_load_messages",
            "ayna_create_conversation",
        }
        nodes = [
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name in wanted
        ]
        if {node.name for node in nodes} != wanted:
            raise AssertionError("Ayna persistence helper definitions are missing")
        module = ast.Module(body=nodes, type_ignores=[])
        cls.compiled_helpers = compile(module, str(app_path), "exec")

    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = sqlite3.Row
        self.connection.executescript(
            """
            CREATE TABLE users (id TEXT PRIMARY KEY);
            CREATE TABLE ai_conversations (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                title TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE ai_messages (
                id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            INSERT INTO users (id) VALUES ('user-a'), ('user-b');
            """
        )

        def db_execute(query, values=()):
            try:
                self.connection.execute(query, values)
                self.connection.commit()
                return True
            except sqlite3.Error:
                self.connection.rollback()
                return False

        def db_fetch_one(query, values=()):
            row = self.connection.execute(query, values).fetchone()
            return dict(row) if row else None

        def db_fetch_all(query, values=()):
            return [
                dict(row)
                for row in self.connection.execute(query, values).fetchall()
            ]

        self.namespace = {
            "db_execute": db_execute,
            "db_fetch_one": db_fetch_one,
            "db_fetch_all": db_fetch_all,
            "datetime": datetime,
            "secrets": secrets,
        }
        exec(self.compiled_helpers, self.namespace)

    def tearDown(self):
        self.connection.close()

    def test_conversation_creation_returns_distinct_exact_ids(self):
        create = self.namespace["ayna_create_conversation"]
        first = create("user-a", "Same title")
        second = create("user-a", "Same title")

        self.assertTrue(first)
        self.assertTrue(second)
        self.assertNotEqual(first, second)
        stored = {
            row["id"]
            for row in self.connection.execute(
                "SELECT id FROM ai_conversations WHERE user_id = 'user-a'"
            )
        }
        self.assertEqual(stored, {first, second})

    def test_invalid_conversation_creation_is_rejected(self):
        create = self.namespace["ayna_create_conversation"]
        self.assertIsNone(create("", "Title"))
        self.assertIsNone(create("user-a", None))
        count = self.connection.execute(
            "SELECT COUNT(*) FROM ai_conversations"
        ).fetchone()[0]
        self.assertEqual(count, 0)

    def test_owner_can_save_and_load_messages(self):
        create = self.namespace["ayna_create_conversation"]
        save = self.namespace["ayna_save_message"]
        load = self.namespace["ayna_load_messages"]
        conversation_id = create("user-a", "Research")

        self.assertTrue(save(
            "user-a", conversation_id, "user", "Explain the CSTC loop."
        ))
        self.assertTrue(save(
            "user-a", conversation_id, "assistant", "It is a circuit..."
        ))
        messages = load("user-a", conversation_id)
        self.assertEqual([item["role"] for item in messages], ["user", "assistant"])
        self.assertEqual(messages[0]["content"], "Explain the CSTC loop.")
        message_ids = [
            row["id"]
            for row in self.connection.execute(
                "SELECT id FROM ai_messages ORDER BY created_at ASC"
            )
        ]
        self.assertTrue(all(message_ids))
        self.assertEqual(len(message_ids), len(set(message_ids)))

    def test_non_owner_cannot_read_or_write_another_users_conversation(self):
        create = self.namespace["ayna_create_conversation"]
        save = self.namespace["ayna_save_message"]
        load = self.namespace["ayna_load_messages"]
        owns = self.namespace["ayna_user_owns_conversation"]
        conversation_id = create("user-a", "Private chat")

        self.assertFalse(owns("user-b", conversation_id))
        self.assertFalse(save(
            "user-b", conversation_id, "user", "Unauthorized message"
        ))
        self.assertEqual(load("user-b", conversation_id), [])
        self.assertEqual(load("user-a", conversation_id), [])

    def test_invalid_message_role_is_rejected(self):
        conversation_id = self.namespace["ayna_create_conversation"](
            "user-a", "Research"
        )
        save = self.namespace["ayna_save_message"]
        self.assertFalse(save(
            "user-a", conversation_id, "system", "Injected system role"
        ))
        self.assertEqual(
            self.connection.execute(
                "SELECT COUNT(*) FROM ai_messages"
            ).fetchone()[0],
            0,
        )


if __name__ == "__main__":
    unittest.main()
