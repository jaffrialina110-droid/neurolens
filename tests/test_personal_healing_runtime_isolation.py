"""Runtime SQLite isolation tests for encrypted Personal Healing records."""
import ast
import json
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


def extract_functions(names):
    tree = ast.parse(APP_SOURCE, filename="app.py")
    selected = [
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name in names
    ]
    found = {node.name for node in selected}
    if found != set(names):
        raise AssertionError(f"Missing production functions: {set(names) - found}")
    module = ast.Module(body=selected, type_ignores=[])
    ast.fix_missing_locations(module)
    return compile(module, "app.py", "exec")


class PersonalHealingRuntimeIsolationTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database = os.path.join(self.temp_dir.name, "healing.sqlite3")
        self.session = SimpleNamespace(session_state=SimpleNamespace(user_id="account-A"))
        self.authenticated = True
        self.master_key = b"account-A-test-key"
        self.reads = []
        self.writes = []

        def connect():
            connection = sqlite3.connect(self.database)
            connection.row_factory = sqlite3.Row
            return connection

        def db_execute(query, values=()):
            self.writes.append((query, values))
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
            self.reads.append((query, values))
            connection = connect()
            try:
                row = connection.execute(query, values).fetchone()
                return dict(row) if row else None
            finally:
                connection.close()

        def db_fetch_all(query, values=()):
            self.reads.append((query, values))
            connection = connect()
            try:
                return [dict(row) for row in connection.execute(query, values)]
            finally:
                connection.close()

        def encrypt_private_data(payload, key):
            return key.hex() + ":" + payload

        def decrypt_private_data(payload, key):
            prefix = key.hex() + ":"
            if not isinstance(payload, str) or not payload.startswith(prefix):
                raise ValueError("wrong synthetic key")
            return payload[len(prefix):]

        self.namespace = {
            "require_login": lambda: self.authenticated,
            "private_session_master_key": lambda: self.master_key,
            "st": self.session,
            "db_execute": db_execute,
            "db_fetch_one": db_fetch_one,
            "db_fetch_all": db_fetch_all,
            "encrypt_private_data": encrypt_private_data,
            "decrypt_private_data": decrypt_private_data,
            "secrets": secrets,
            "datetime": datetime,
            "json": json,
            "sqlite3": sqlite3,
        }
        connection = connect()
        connection.execute(
            """
            CREATE TABLE personal_healing_entries (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                encrypted_content TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        connection.commit()
        connection.close()

        exec(extract_functions((
            "save_private_healing_record",
            "get_private_healing_records",
            "delete_private_healing_record",
        )), self.namespace)

    def tearDown(self):
        self.temp_dir.cleanup()

    def switch_account(self, user_id, key):
        self.session.session_state.user_id = user_id
        self.master_key = key

    def test_account_b_cannot_read_account_a_healing_records(self):
        self.assertTrue(self.namespace["save_private_healing_record"](
            "reflection", {"text": "Account A private reflection"}
        ))
        self.switch_account("account-B", b"account-B-test-key")
        records = self.namespace["get_private_healing_records"]()
        self.assertEqual(records, [])
        query, values = self.reads[-1]
        normalized = " ".join(query.lower().split())
        self.assertIn("where user_id = ?", normalized)
        self.assertEqual(values, ("account-B",))

    def test_account_b_cannot_delete_account_a_healing_record(self):
        self.assertTrue(self.namespace["save_private_healing_record"](
            "checkin", {"mood": "private"}
        ))
        connection = sqlite3.connect(self.database)
        record_id = connection.execute(
            "SELECT id FROM personal_healing_entries WHERE user_id = ?",
            ("account-A",),
        ).fetchone()[0]
        connection.close()

        self.switch_account("account-B", b"account-B-test-key")
        self.assertFalse(self.namespace["delete_private_healing_record"](record_id))
        connection = sqlite3.connect(self.database)
        row = connection.execute(
            "SELECT user_id FROM personal_healing_entries WHERE id = ?",
            (record_id,),
        ).fetchone()
        connection.close()
        self.assertEqual(row, ("account-A",))

    def test_account_a_can_read_own_decrypted_healing_record(self):
        self.assertTrue(self.namespace["save_private_healing_record"](
            "reflection", {"text": "My own private reflection"}
        ))
        records = self.namespace["get_private_healing_records"]()
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["type"], "reflection")
        self.assertEqual(records[0]["data"]["text"], "My own private reflection")

    def test_locked_or_unauthenticated_account_cannot_read_healing_records(self):
        self.assertTrue(self.namespace["save_private_healing_record"](
            "checkin", {"mood": "private"}
        ))
        self.reads.clear()
        self.master_key = None
        self.assertEqual(self.namespace["get_private_healing_records"](), [])
        self.assertEqual(self.reads, [])

        self.master_key = b"account-A-test-key"
        self.authenticated = False
        self.assertEqual(self.namespace["get_private_healing_records"](), [])
        self.assertEqual(self.reads, [])


if __name__ == "__main__":
    unittest.main()
