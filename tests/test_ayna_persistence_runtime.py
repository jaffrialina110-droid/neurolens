"""Runtime regression tests for Ayna conversation persistence and ownership."""
import ast
import os
import secrets
import sqlite3
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace


ROOT = Path(__file__).resolve().parents[1]
APP_SOURCE = (ROOT / "app.py").read_text(encoding="utf-8")


def extract_ayna_functions():
    tree = ast.parse(APP_SOURCE, filename="app.py")
    names = {
        "ayna_save_message",
        "ayna_load_messages",
        "ayna_create_conversation",
    }
    selected = [
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name in names
    ]
    if {node.name for node in selected} != names:
        raise AssertionError("Ayna persistence functions are missing")
    module = ast.Module(body=selected, type_ignores=[])
    ast.fix_missing_locations(module)
    return compile(module, "app.py", "exec")


class AynaPersistenceRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database = os.path.join(self.temp_dir.name, "ayna.sqlite3")
        self.session_state = {
            "authenticated": True,
            "user_id": "account-A",
        }
        self.st = SimpleNamespace(session_state=self.session_state)

        def connect():
            connection = sqlite3.connect(self.database)
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            return connection

        def db_execute(query, values=()):
            connection = connect()
            try:
                connection.execute(query, values)
                connection.commit()
                return True
            except sqlite3.Error:
                connection.rollback()
                return False
            finally:
                connection.close()

        def db_fetch_one(query, values=()):
            connection = connect()
            try:
                row = connection.execute(query, values).fetchone()
                return dict(row) if row else None
            finally:
                connection.close()

        def db_fetch_all(query, values=()):
            connection = connect()
            try:
                return [
                    dict(row)
                    for row in connection.execute(query, values).fetchall()
                ]
            finally:
                connection.close()

        connection = connect()
        connection.executescript(
            """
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
                created_at TEXT NOT NULL,
                FOREIGN KEY(conversation_id) REFERENCES ai_conversations(id)
            );
            """
        )
        connection.commit()
        connection.close()

        self.namespace = {
            "require_login": lambda: self.session_state.get("authenticated") is True,
            "st": self.st,
            "db_execute": db_execute,
            "db_fetch_one": db_fetch_one,
            "db_fetch_all": db_fetch_all,
            "secrets": secrets,
            "datetime": datetime,
        }
        exec(extract_ayna_functions(), self.namespace)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_conversation_creation_supplies_required_ids_and_timestamps(self):
        conversation_id = self.namespace["ayna_create_conversation"](
            "account-A", "A cognitive neuroscience question"
        )
        self.assertIsInstance(conversation_id, str)
        row = self.namespace["db_fetch_one"](
            "SELECT * FROM ai_conversations WHERE id = ?",
            (conversation_id,),
        )
        self.assertEqual(row["user_id"], "account-A")
        self.assertEqual(row["title"], "A cognitive neuroscience question")
        self.assertTrue(row["created_at"])
        self.assertTrue(row["updated_at"])

    def test_conversation_creation_rejects_another_account_id(self):
        self.assertIsNone(
            self.namespace["ayna_create_conversation"](
                "account-B", "spoofed account"
            )
        )
        self.assertEqual(
            self.namespace["db_fetch_one"](
                "SELECT COUNT(*) AS count FROM ai_conversations"
            )["count"],
            0,
        )

    def test_messages_save_and_load_with_required_owner_and_message_id(self):
        conversation_id = self.namespace["ayna_create_conversation"](
            "account-A", "My conversation"
        )
        self.assertTrue(
            self.namespace["ayna_save_message"](
                conversation_id, "user", "What is attention?"
            )
        )
        rows = self.namespace["db_fetch_all"](
            "SELECT id, conversation_id, user_id, role, content "
            "FROM ai_messages WHERE conversation_id = ?",
            (conversation_id,),
        )
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]["id"])
        self.assertEqual(rows[0]["user_id"], "account-A")
        self.assertEqual(rows[0]["role"], "user")
        self.assertEqual(
            self.namespace["ayna_load_messages"](conversation_id)[0]["content"],
            "What is attention?",
        )

    def test_account_cannot_save_or_load_another_accounts_conversation(self):
        conversation_id = self.namespace["ayna_create_conversation"](
            "account-A", "Private conversation"
        )
        self.session_state["user_id"] = "account-B"
        self.assertFalse(
            self.namespace["ayna_save_message"](
                conversation_id, "user", "unauthorized content"
            )
        )
        self.assertEqual(
            self.namespace["ayna_load_messages"](conversation_id),
            [],
        )
        self.assertEqual(
            self.namespace["db_fetch_one"](
                "SELECT COUNT(*) AS count FROM ai_messages"
            )["count"],
            0,
        )

    def test_unauthenticated_session_cannot_create_save_or_load(self):
        conversation_id = self.namespace["ayna_create_conversation"](
            "account-A", "Private conversation"
        )
        self.session_state["authenticated"] = False
        self.assertIsNone(
            self.namespace["ayna_create_conversation"](
                "account-A", "not allowed"
            )
        )
        self.assertFalse(
            self.namespace["ayna_save_message"](
                conversation_id, "user", "not allowed"
            )
        )
        self.assertEqual(
            self.namespace["ayna_load_messages"](conversation_id),
            [],
        )


if __name__ == "__main__":
    unittest.main()
