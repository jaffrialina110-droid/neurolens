"""Real Fernet-at-rest regression test for Personal Healing records."""
import ast
import json
import secrets
import sqlite3
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

from cryptography.fernet import Fernet, InvalidToken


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


class PersonalHealingFernetAtRestTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database = str(Path(self.temp_dir.name) / "healing.sqlite3")
        self.master_key = Fernet.generate_key()
        self.session = SimpleNamespace(
            session_state=SimpleNamespace(user_id="account-A")
        )
        self.authenticated = True

        def connect():
            connection = sqlite3.connect(self.database)
            connection.row_factory = sqlite3.Row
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

        def db_fetch_all(query, values=()):
            connection = connect()
            try:
                return [dict(row) for row in connection.execute(query, values)]
            finally:
                connection.close()

        def db_fetch_one(query, values=()):
            connection = connect()
            try:
                row = connection.execute(query, values).fetchone()
                return dict(row) if row else None
            finally:
                connection.close()

        connection = connect()
        connection.execute("""
            CREATE TABLE personal_healing_entries (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                encrypted_content TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        connection.commit()
        connection.close()

        self.namespace = {
            "require_login": lambda: self.authenticated,
            "private_session_master_key": lambda: self.master_key,
            "st": self.session,
            "db_execute": db_execute,
            "db_fetch_all": db_fetch_all,
            "db_fetch_one": db_fetch_one,
            "encrypt_private_data": lambda data, key: Fernet(key).encrypt(
                data.encode("utf-8")
            ).decode("ascii"),
            "decrypt_private_data": lambda data, key: Fernet(key).decrypt(
                data.encode("ascii")
            ).decode("utf-8"),
            "secrets": secrets,
            "datetime": datetime,
            "json": json,
            "sqlite3": sqlite3,
            "InvalidToken": InvalidToken,
        }
        exec(extract_functions((
            "save_private_healing_record",
            "get_private_healing_records",
            "delete_private_healing_record",
        )), self.namespace)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_database_contains_ciphertext_not_private_reflection(self):
        private_text = "A highly personal reflection that must not be stored as plaintext."
        self.assertTrue(self.namespace["save_private_healing_record"](
            "reflection", {"text": private_text}
        ))

        connection = sqlite3.connect(self.database)
        stored = connection.execute(
            "SELECT encrypted_content FROM personal_healing_entries "
            "WHERE user_id = ?", ("account-A",)
        ).fetchone()[0]
        connection.close()

        self.assertNotIn(private_text, stored)
        self.assertNotIn(private_text.encode("utf-8"), stored.encode("utf-8"))
        self.assertTrue(stored.startswith("gAAAA"))
        records = self.namespace["get_private_healing_records"]()
        self.assertEqual(records[0]["data"]["text"], private_text)

    def test_wrong_vault_key_does_not_reveal_reflection(self):
        self.assertTrue(self.namespace["save_private_healing_record"](
            "checkin", {"note": "Account A private note"}
        ))
        self.master_key = Fernet.generate_key()
        self.assertEqual(self.namespace["get_private_healing_records"](), [])

    def test_tampered_ciphertext_is_not_displayed(self):
        private_text = "Tamper-resistant private healing reflection"
        self.assertTrue(self.namespace["save_private_healing_record"](
            "reflection", {"text": private_text}
        ))
        connection = sqlite3.connect(self.database)
        stored = connection.execute(
            "SELECT id, encrypted_content FROM personal_healing_entries"
        ).fetchone()
        tampered = stored[1][:-1] + ("A" if stored[1][-1] != "A" else "B")
        connection.execute(
            "UPDATE personal_healing_entries SET encrypted_content = ? WHERE id = ?",
            (tampered, stored[0]),
        )
        connection.commit()
        connection.close()

        self.assertEqual(self.namespace["get_private_healing_records"](), [])

    def test_account_cannot_read_or_delete_another_accounts_record(self):
        self.assertTrue(self.namespace["save_private_healing_record"](
            "reflection", {"text": "Account A only"}
        ))
        connection = sqlite3.connect(self.database)
        record_id = connection.execute(
            "SELECT id FROM personal_healing_entries WHERE user_id = ?",
            ("account-A",),
        ).fetchone()[0]
        connection.close()

        self.session.session_state.user_id = "account-B"
        self.assertEqual(self.namespace["get_private_healing_records"](), [])
        self.assertFalse(self.namespace["delete_private_healing_record"](record_id))

        connection = sqlite3.connect(self.database)
        remaining = connection.execute(
            "SELECT COUNT(*) FROM personal_healing_entries WHERE id = ?",
            (record_id,),
        ).fetchone()[0]
        connection.close()
        self.assertEqual(remaining, 1)

    def test_locked_or_logged_out_vault_cannot_delete_record(self):
        self.assertTrue(self.namespace["save_private_healing_record"](
            "checkin", {"mood": "calm"}
        ))
        connection = sqlite3.connect(self.database)
        record_id = connection.execute(
            "SELECT id FROM personal_healing_entries"
        ).fetchone()[0]
        connection.close()

        self.master_key = None
        self.assertFalse(self.namespace["delete_private_healing_record"](record_id))
        self.master_key = Fernet.generate_key()
        self.authenticated = False
        self.assertFalse(self.namespace["delete_private_healing_record"](record_id))

        connection = sqlite3.connect(self.database)
        remaining = connection.execute(
            "SELECT COUNT(*) FROM personal_healing_entries WHERE id = ?",
            (record_id,),
        ).fetchone()[0]
        connection.close()
        self.assertEqual(remaining, 1)

    def test_owner_can_permanently_delete_own_record(self):
        self.assertTrue(self.namespace["save_private_healing_record"](
            "reflection", {"text": "Delete this private reflection"}
        ))
        connection = sqlite3.connect(self.database)
        record_id = connection.execute(
            "SELECT id FROM personal_healing_entries WHERE user_id = ?",
            ("account-A",),
        ).fetchone()[0]
        connection.close()

        self.assertTrue(self.namespace["delete_private_healing_record"](record_id))
        self.assertEqual(self.namespace["get_private_healing_records"](), [])

        connection = sqlite3.connect(self.database)
        remaining = connection.execute(
            "SELECT COUNT(*) FROM personal_healing_entries WHERE id = ?",
            (record_id,),
        ).fetchone()[0]
        connection.close()
        self.assertEqual(remaining, 0)


if __name__ == "__main__":
    unittest.main()
