"""Runtime isolation tests for encrypted Personal Healing records."""
import ast
import base64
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


class InvalidToken(Exception):
    pass


class PersonalHealingRecordsRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database = os.path.join(self.temp_dir.name, "healing.sqlite3")
        self.session = SimpleNamespace(
            session_state=SimpleNamespace(user_id="account-A")
        )
        self.authenticated = True
        self.master_key = b"test-master-key"
        self.writes = []
        self.reads = []

        def connect():
            connection = sqlite3.connect(self.database)
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            return connection

        def db_execute(query, values=()):
            self.writes.append((query, values))
            connection = connect()
            try:
                connection.execute(query, values)
                connection.commit()
                return True
            except sqlite3.Error:
                return False
            finally:
                connection.close()

        def db_fetch_all(query, values=()):
            self.reads.append((query, values))
            connection = connect()
            try:
                return [dict(row) for row in connection.execute(query, values)]
            finally:
                connection.close()

        # Reversible encoding stub for runtime isolation tests only. Production
        # encryption is covered by the Private Vault cryptography test suite.
        def encrypt(content, _key):
            encoded = base64.b64encode(content.encode("utf-8")).decode("ascii")
            return "ciphertext::" + encoded

        def decrypt(payload, _key):
            if type(payload) is not str or not payload.startswith("ciphertext::"):
                raise InvalidToken()
            try:
                decoded = base64.b64decode(
                    payload[len("ciphertext::"):], validate=True
                )
                return decoded.decode("utf-8")
            except (ValueError, UnicodeDecodeError):
                raise InvalidToken()

        self.namespace = {
            "require_login": lambda: self.authenticated,
            "private_session_master_key": lambda: self.master_key,
            "st": self.session,
            "db_execute": db_execute,
            "db_fetch_all": db_fetch_all,
            "encrypt_private_data": encrypt,
            "decrypt_private_data": decrypt,
            "secrets": secrets,
            "datetime": datetime,
            "json": json,
            "sqlite3": sqlite3,
            "InvalidToken": InvalidToken,
        }
        connection = connect()
        connection.executescript("""
            CREATE TABLE users (id TEXT PRIMARY KEY);
            INSERT INTO users(id) VALUES ('account-A'), ('account-B');
            CREATE TABLE personal_healing_entries (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL REFERENCES users(id),
                encrypted_content TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
        """)
        connection.commit()
        connection.close()
        exec(extract_functions((
            "save_private_healing_record",
            "get_private_healing_records",
        )), self.namespace)

    def tearDown(self):
        self.temp_dir.cleanup()

    def switch_account(self, user_id):
        self.session.session_state.user_id = user_id

    def test_saved_record_is_encrypted_at_rest_and_owner_can_read_it(self):
        record = {"mood": "calm", "energy": "moderate"}
        self.assertTrue(self.namespace["save_private_healing_record"]("checkin", record))
        connection = sqlite3.connect(self.database)
        stored = connection.execute(
            "SELECT encrypted_content FROM personal_healing_entries WHERE user_id = ?",
            ("account-A",),
        ).fetchone()[0]
        connection.close()
        self.assertTrue(stored.startswith("ciphertext::"))
        self.assertNotIn("calm", stored)
        records = self.namespace["get_private_healing_records"]()
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["type"], "checkin")
        self.assertEqual(records[0]["data"], record)

    def test_second_account_cannot_read_first_accounts_records(self):
        self.assertTrue(self.namespace["save_private_healing_record"](
            "reflection", {"text": "private account A reflection"}
        ))
        self.switch_account("account-B")
        self.assertEqual(self.namespace["get_private_healing_records"](), [])
        self.assertEqual(self.reads[-1][1], ("account-B",))

    def test_unauthenticated_or_locked_session_cannot_read_or_save(self):
        self.authenticated = False
        self.assertFalse(self.namespace["save_private_healing_record"](
            "checkin", {"mood": "calm"}
        ))
        self.assertEqual(self.namespace["get_private_healing_records"](), [])
        self.assertEqual(self.writes, [])
        self.assertEqual(self.reads, [])

        self.authenticated = True
        self.master_key = None
        self.assertFalse(self.namespace["save_private_healing_record"](
            "checkin", {"mood": "calm"}
        ))
        self.assertEqual(self.namespace["get_private_healing_records"](), [])
        self.assertEqual(self.writes, [])
        self.assertEqual(self.reads, [])

    def test_invalid_record_type_including_unhashable_value_is_rejected(self):
        self.assertFalse(self.namespace["save_private_healing_record"](
            ["checkin"], {"mood": "calm"}
        ))
        self.assertFalse(self.namespace["save_private_healing_record"](
            "unknown", {"mood": "calm"}
        ))
        self.assertEqual(self.writes, [])

    def test_corrupt_ciphertext_is_omitted_without_leaking_payload(self):
        connection = sqlite3.connect(self.database)
        connection.execute(
            "INSERT INTO personal_healing_entries VALUES (?, ?, ?, ?)",
            ("bad-record", "account-A", "tampered-payload", "not-a-date"),
        )
        connection.commit()
        connection.close()
        self.assertEqual(self.namespace["get_private_healing_records"](), [])

    def test_record_types_are_restricted_to_checkin_and_reflection(self):
        self.assertTrue(self.namespace["save_private_healing_record"](
            "reflection", {"text": "A private reflection"}
        ))
        self.assertFalse(self.namespace["save_private_healing_record"](
            "journal", {"text": "wrong record type"}
        ))
        records = self.namespace["get_private_healing_records"]()
        self.assertEqual([item["type"] for item in records], ["reflection"])


if __name__ == "__main__":
    unittest.main()
