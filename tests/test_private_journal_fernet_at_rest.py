"""Real Fernet-at-rest regression tests for Private Journal entries."""
import ast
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


class PrivateJournalFernetAtRestTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database = str(Path(self.temp_dir.name) / "journal.sqlite3")
        self.master_key = Fernet.generate_key()
        self.session = SimpleNamespace(
            session_state=SimpleNamespace(user_id="account-A"),
            error=lambda *_args, **_kwargs: None,
            warning=lambda *_args, **_kwargs: None,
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

        connection = connect()
        connection.execute("""
            CREATE TABLE journal_entries (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                encrypted_content TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        connection.commit()
        connection.close()

        self.namespace = {
            "require_login": lambda: self.authenticated,
            "private_session_master_key": lambda: self.master_key,
            "st": self.session,
            "get_local_db": connect,
            "db_execute": db_execute,
            "db_fetch_all": db_fetch_all,
            "encrypt_private_data": lambda data, key: Fernet(key).encrypt(
                data.encode("utf-8")
            ).decode("ascii"),
            "decrypt_private_data": lambda data, key: Fernet(key).decrypt(
                data.encode("ascii")
            ).decode("utf-8"),
            "create_audit_log": lambda *_args: None,
            "secrets": secrets,
            "datetime": datetime,
            "sqlite3": sqlite3,
            "re": __import__("re"),
            "InvalidToken": InvalidToken,
        }
        exec(extract_functions((
            "save_private_journal_entry",
            "get_private_journal_entries",
            "delete_private_journal_entry",
        )), self.namespace)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_database_contains_fernet_ciphertext_not_plaintext(self):
        private_text = "A private journal reflection that must remain encrypted."
        self.assertTrue(self.namespace["save_private_journal_entry"](private_text))

        connection = sqlite3.connect(self.database)
        stored = connection.execute(
            "SELECT encrypted_content FROM journal_entries WHERE user_id = ?",
            ("account-A",),
        ).fetchone()[0]
        connection.close()

        self.assertNotIn(private_text, stored)
        self.assertTrue(stored.startswith("gAAAA"))
        entries = self.namespace["get_private_journal_entries"]()
        self.assertEqual(entries[0]["content"], private_text)

    def test_wrong_vault_key_does_not_reveal_journal_entry(self):
        self.assertTrue(self.namespace["save_private_journal_entry"](
            "Account A confidential journal text"
        ))
        self.master_key = Fernet.generate_key()
        entries = self.namespace["get_private_journal_entries"]()
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["content"], "[Unable to decrypt entry]")

    def test_tampered_ciphertext_is_never_returned_as_plaintext(self):
        private_text = "Tamper-resistant private journal reflection"
        self.assertTrue(self.namespace["save_private_journal_entry"](private_text))
        connection = sqlite3.connect(self.database)
        stored = connection.execute(
            "SELECT id, encrypted_content FROM journal_entries"
        ).fetchone()
        tampered = stored[1][:-1] + ("A" if stored[1][-1] != "A" else "B")
        connection.execute(
            "UPDATE journal_entries SET encrypted_content = ? WHERE id = ?",
            (tampered, stored[0]),
        )
        connection.commit()
        connection.close()

        entries = self.namespace["get_private_journal_entries"]()
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["content"], "[Unable to decrypt entry]")
        self.assertNotEqual(entries[0]["content"], private_text)

    def test_account_b_cannot_read_or_delete_account_a_entry(self):
        self.assertTrue(self.namespace["save_private_journal_entry"](
            "Only account A may access this"
        ))
        connection = sqlite3.connect(self.database)
        entry_id = connection.execute(
            "SELECT id FROM journal_entries WHERE user_id = ?",
            ("account-A",),
        ).fetchone()[0]
        connection.close()

        self.session.session_state.user_id = "account-B"
        self.assertEqual(self.namespace["get_private_journal_entries"](), [])
        self.assertFalse(self.namespace["delete_private_journal_entry"](entry_id))

        connection = sqlite3.connect(self.database)
        remaining = connection.execute(
            "SELECT COUNT(*) FROM journal_entries WHERE id = ?",
            (entry_id,),
        ).fetchone()[0]
        connection.close()
        self.assertEqual(remaining, 1)

    def test_locked_or_logged_out_vault_cannot_delete_entry(self):
        self.assertTrue(self.namespace["save_private_journal_entry"](
            "Keep this while the vault is locked"
        ))
        connection = sqlite3.connect(self.database)
        entry_id = connection.execute(
            "SELECT id FROM journal_entries"
        ).fetchone()[0]
        connection.close()

        self.master_key = None
        self.assertFalse(self.namespace["delete_private_journal_entry"](entry_id))
        self.master_key = Fernet.generate_key()
        self.authenticated = False
        self.assertFalse(self.namespace["delete_private_journal_entry"](entry_id))

        connection = sqlite3.connect(self.database)
        remaining = connection.execute(
            "SELECT COUNT(*) FROM journal_entries WHERE id = ?",
            (entry_id,),
        ).fetchone()[0]
        connection.close()
        self.assertEqual(remaining, 1)

    def test_owner_can_permanently_delete_own_entry(self):
        self.assertTrue(self.namespace["save_private_journal_entry"](
            "This entry should be permanently deleted"
        ))
        connection = sqlite3.connect(self.database)
        entry_id = connection.execute(
            "SELECT id FROM journal_entries WHERE user_id = ?",
            ("account-A",),
        ).fetchone()[0]
        connection.close()

        self.assertTrue(self.namespace["delete_private_journal_entry"](entry_id))
        self.assertEqual(self.namespace["get_private_journal_entries"](), [])

        connection = sqlite3.connect(self.database)
        remaining = connection.execute(
            "SELECT COUNT(*) FROM journal_entries WHERE id = ?",
            (entry_id,),
        ).fetchone()[0]
        connection.close()
        self.assertEqual(remaining, 0)


if __name__ == "__main__":
    unittest.main()
