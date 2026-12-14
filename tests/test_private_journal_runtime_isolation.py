"""Runtime SQLite tests for the legacy Private Journal CRUD functions.

The production functions are compiled from app.py and exercised against a
disposable SQLite database with an isolated authenticated session.
"""
import ast
import os
import re
import secrets
import sqlite3
import tempfile
import unittest
from datetime import datetime
from types import SimpleNamespace
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
APP_SOURCE = (ROOT / "app.py").read_text(encoding="utf-8")


class InvalidToken(Exception):
    pass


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


class PrivateJournalRuntimeIsolationTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database = os.path.join(self.temp_dir.name, "journal.sqlite3")
        self.session = SimpleNamespace(
            session_state=SimpleNamespace(user_id="account-A"),
            error=lambda *_args, **_kwargs: None,
            warning=lambda *_args, **_kwargs: None,
        )
        self.authenticated = True
        self.master_key = b"test-master-key"
        self.database_reads = []
        self.database_writes = []

        def get_local_db():
            connection = sqlite3.connect(self.database)
            connection.row_factory = sqlite3.Row
            return connection

        def db_execute(query, values=()):
            self.database_writes.append((query, values))
            connection = get_local_db()
            try:
                connection.execute(query, values)
                connection.commit()
                return True
            except sqlite3.Error:
                return False
            finally:
                connection.close()

        def db_fetch_all(query, values=()):
            self.database_reads.append((query, values))
            connection = get_local_db()
            try:
                return [dict(row) for row in connection.execute(query, values)]
            finally:
                connection.close()

        def encrypt_private_data(content, _key):
            return "test-cipher:" + content

        def decrypt_private_data(payload, _key):
            if not isinstance(payload, str) or not payload.startswith("test-cipher:"):
                raise InvalidToken()
            return payload[len("test-cipher:"):]

        self.namespace = {
            "require_login": lambda: self.authenticated,
            "private_session_master_key": lambda: self.master_key,
            "st": self.session,
            "get_local_db": get_local_db,
            "db_execute": db_execute,
            "db_fetch_all": db_fetch_all,
            "encrypt_private_data": encrypt_private_data,
            "decrypt_private_data": decrypt_private_data,
            "create_audit_log": lambda *_args: None,
            "secrets": secrets,
            "datetime": datetime,
            "sqlite3": sqlite3,
            "re": re,
            "InvalidToken": InvalidToken,
        }
        connection = get_local_db()
        connection.execute(
            """
            CREATE TABLE journal_entries (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                encrypted_content TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        connection.commit()
        connection.close()

        code = extract_functions((
            "save_private_journal_entry",
            "get_private_journal_entries",
            "delete_private_journal_entry",
        ))
        exec(code, self.namespace)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _switch_account(self, user_id):
        self.session.session_state.user_id = user_id

    def test_account_b_cannot_read_account_a_journal_entry(self):
        self.assertTrue(self.namespace["save_private_journal_entry"]("A private note"))
        self._switch_account("account-B")
        self.assertEqual(self.namespace["get_private_journal_entries"](), [])

    def test_account_b_cannot_delete_account_a_entry(self):
        self.assertTrue(self.namespace["save_private_journal_entry"]("Keep this private"))
        self._switch_account("account-B")
        connection = sqlite3.connect(self.database)
        entry_id = connection.execute(
            "SELECT id FROM journal_entries WHERE user_id = ?",
            ("account-A",),
        ).fetchone()[0]
        connection.close()

        self.assertFalse(self.namespace["delete_private_journal_entry"](entry_id))
        connection = sqlite3.connect(self.database)
        row = connection.execute(
            "SELECT user_id, encrypted_content FROM journal_entries WHERE id = ?",
            (entry_id,),
        ).fetchone()
        connection.close()
        self.assertEqual(row, ("account-A", "test-cipher:Keep this private"))

    def test_owner_can_read_and_delete_own_entry(self):
        self.assertTrue(self.namespace["save_private_journal_entry"]("My own note"))
        entries = self.namespace["get_private_journal_entries"]()
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["content"], "My own note")

        self.assertTrue(self.namespace["delete_private_journal_entry"](entries[0]["id"]))
        self.assertEqual(self.namespace["get_private_journal_entries"](), [])

    def test_delete_returns_false_when_entry_does_not_exist(self):
        self.assertFalse(
            self.namespace["delete_private_journal_entry"]("a" * 32)
        )

    def test_invalid_entry_id_is_rejected_before_database_write(self):
        self.assertFalse(
            self.namespace["delete_private_journal_entry"]("../account-A")
        )

    def test_corrupted_ciphertext_returns_safe_placeholder(self):
        connection = sqlite3.connect(self.database)
        connection.execute(
            """
            INSERT INTO journal_entries
            (id, user_id, encrypted_content, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            ("b" * 32, "account-A", "corrupted-payload", "not-a-date", "not-a-date"),
        )
        connection.commit()
        connection.close()

        entries = self.namespace["get_private_journal_entries"]()
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["content"], "[Unable to decrypt entry]")

    def test_unauthenticated_user_cannot_read_save_or_delete_entries(self):
        self.assertTrue(self.namespace["save_private_journal_entry"]("Account A note"))
        self.authenticated = False
        self.database_reads.clear()
        self.database_writes.clear()
        self.assertEqual(self.namespace["get_private_journal_entries"](), [])
        self.assertFalse(self.namespace["save_private_journal_entry"]("Blocked note"))
        self.assertFalse(self.namespace["delete_private_journal_entry"]("a" * 32))
        self.assertEqual(self.database_reads, [])
        self.assertEqual(self.database_writes, [])

    def test_locked_vault_cannot_read_save_or_delete_entries(self):
        self.master_key = None
        self.assertEqual(self.namespace["get_private_journal_entries"](), [])
        self.assertFalse(self.namespace["save_private_journal_entry"]("Blocked note"))
        self.assertFalse(self.namespace["delete_private_journal_entry"]("a" * 32))
        self.assertEqual(self.database_reads, [])
        self.assertEqual(self.database_writes, [])

    def test_database_read_error_fails_closed_without_exposing_exception(self):
        def fail_read(_query, _values=()):
            raise sqlite3.OperationalError("synthetic database failure")

        self.namespace["db_fetch_all"] = fail_read
        self.assertEqual(self.namespace["get_private_journal_entries"](), [])

    def test_database_write_failure_does_not_report_saved_entry(self):
        self.namespace["db_execute"] = lambda _query, _values=(): False
        self.assertFalse(self.namespace["save_private_journal_entry"]("Not persisted"))
        connection = sqlite3.connect(self.database)
        count = connection.execute(
            "SELECT COUNT(*) FROM journal_entries WHERE user_id = ?",
            ("account-A",),
        ).fetchone()[0]
        connection.close()
        self.assertEqual(count, 0)

    def test_delete_database_error_fails_closed(self):
        class FailingConnection:
            def execute(self, *_args, **_kwargs):
                raise sqlite3.OperationalError("synthetic database failure")

            def close(self):
                return None

        self.namespace["get_local_db"] = lambda: FailingConnection()
        self.assertFalse(self.namespace["delete_private_journal_entry"]("a" * 32))

    def test_commit_failure_rolls_back_journal_deletion(self):
        self.assertTrue(
            self.namespace["save_private_journal_entry"](
                "Keep encrypted entry if commit fails"
            )
        )
        connection = sqlite3.connect(self.database)
        entry_id = connection.execute(
            "SELECT id FROM journal_entries WHERE user_id = ?",
            ("account-A",),
        ).fetchone()[0]
        connection.close()

        real_connect = self.namespace["get_local_db"]

        class CommitFailingConnection:
            def __init__(self, inner):
                self.inner = inner

            def execute(self, *args, **kwargs):
                return self.inner.execute(*args, **kwargs)

            def commit(self):
                raise sqlite3.OperationalError("simulated commit failure")

            def close(self):
                self.inner.close()

        self.namespace["get_local_db"] = lambda: CommitFailingConnection(
            real_connect()
        )

        self.assertFalse(
            self.namespace["delete_private_journal_entry"](entry_id)
        )

        self.namespace["get_local_db"] = real_connect
        connection = sqlite3.connect(self.database)
        row = connection.execute(
            "SELECT user_id, encrypted_content FROM journal_entries WHERE id = ?",
            (entry_id,),
        ).fetchone()
        connection.close()
        self.assertEqual(
            row,
            ("account-A", "test-cipher:Keep encrypted entry if commit fails"),
        )

    def test_encryption_failure_does_not_save_a_journal_entry(self):
        def fail_encryption(_content, _key):
            raise ValueError("simulated encryption failure")

        self.namespace["encrypt_private_data"] = fail_encryption
        self.assertFalse(
            self.namespace["save_private_journal_entry"]("Do not persist this")
        )
        connection = sqlite3.connect(self.database)
        count = connection.execute(
            "SELECT COUNT(*) FROM journal_entries WHERE user_id = ?",
            ("account-A",),
        ).fetchone()[0]
        connection.close()
        self.assertEqual(count, 0)


if __name__ == "__main__":
    unittest.main()
