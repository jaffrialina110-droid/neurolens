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
from cryptography.fernet import Fernet, InvalidToken


ROOT = Path(__file__).resolve().parents[1]
APP_SOURCE = (ROOT / "app.py").read_text(encoding="utf-8")


def extract_functions():
    tree = ast.parse(APP_SOURCE, filename="app.py")
    names = {"save_private_healing_record", "get_private_healing_records", "delete_private_healing_record", "clear_private_session", "clear_account_scoped_session_data"}
    selected = [
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name in names
    ]
    found = {node.name for node in selected}
    if found != names:
        raise AssertionError(f"Missing production functions: {names - found}")
    module = ast.Module(body=selected, type_ignores=[])
    ast.fix_missing_locations(module)
    return compile(module, "app.py", "exec")


class PrivateHealingRuntimeIsolationTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database = os.path.join(self.temp_dir.name, "healing.sqlite3")
        self.user_id = "account-A"
        self.authenticated = True
        self.master_key = Fernet.generate_key()
        self.reads = []
        self.writes = []

        def connect():
            connection = sqlite3.connect(self.database, timeout=10)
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

        def db_fetch_all(query, values=()):
            self.reads.append((query, values))
            connection = connect()
            try:
                return [dict(row) for row in connection.execute(query, values)]
            finally:
                connection.close()

        def encrypt(value, key):
            return Fernet(key).encrypt(value.encode("utf-8")).decode("utf-8")

        def decrypt(value, key):
            return Fernet(key).decrypt(value.encode("utf-8")).decode("utf-8")

        class SessionState(dict):
            def __getattr__(state, name):
                try:
                    return state[name]
                except KeyError as error:
                    raise AttributeError(name) from error

            def __setattr__(state, name, value):
                state[name] = value

        self.session_state = SessionState(user_id=self.user_id)
        self.namespace = {
            "require_login": lambda: self.authenticated,
            "private_session_master_key": lambda: self.master_key,
            "st": type("State", (), {"session_state": self.session_state})(),
            "db_execute": db_execute,
            "db_fetch_all": db_fetch_all,
            "db_fetch_one": lambda query, values=(): next(iter(db_fetch_all(query, values)), None),
            "encrypt_private_data": encrypt,
            "decrypt_private_data": decrypt,
            "secrets": secrets,
            "datetime": datetime,
            "json": json,
            "sqlite3": sqlite3,
            "InvalidToken": InvalidToken,
        }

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
        exec(extract_functions(), self.namespace)

    def tearDown(self):
        self.temp_dir.cleanup()

    def switch_account(self, user_id):
        self.namespace["st"].session_state.user_id = user_id

    def test_saved_record_is_encrypted_and_never_stored_as_plaintext(self):
        record = {"mood": "worried", "note": "private reflection"}
        self.assertTrue(self.namespace["save_private_healing_record"](
            "reflection", record
        ))
        connection = sqlite3.connect(self.database)
        stored = connection.execute(
            "SELECT encrypted_content FROM personal_healing_entries"
        ).fetchone()[0]
        connection.close()
        self.assertNotIn("private reflection", stored)
        decoded = Fernet(self.master_key).decrypt(stored.encode("utf-8")).decode("utf-8")
        self.assertEqual(decoded, json.dumps(
            {"type": "reflection", "data": record},
            ensure_ascii=False,
            separators=(",", ":"),
        ))
        self.assertEqual(
            self.namespace["get_private_healing_records"]()[0]["data"],
            record,
        )

    def test_other_account_cannot_read_or_append_to_account_a_records(self):
        self.namespace["save_private_healing_record"](
            "checkin", {"mood": "calm"}
        )
        self.switch_account("account-B")
        self.assertEqual(self.namespace["get_private_healing_records"](), [])
        self.namespace["save_private_healing_record"](
            "reflection", {"note": "account B"}
        )
        connection = sqlite3.connect(self.database)
        owners = sorted(row[0] for row in connection.execute(
            "SELECT user_id FROM personal_healing_entries"
        ))
        connection.close()
        self.assertEqual(owners, ["account-A", "account-B"])

    def test_unauthenticated_or_locked_vault_cannot_read_or_write(self):
        self.authenticated = False
        self.assertEqual(self.namespace["get_private_healing_records"](), [])
        self.assertFalse(self.namespace["save_private_healing_record"](
            "checkin", {"mood": "sad"}
        ))
        self.assertEqual(self.reads, [])
        self.assertEqual(self.writes, [])

        self.authenticated = True
        self.master_key = None
        self.assertEqual(self.namespace["get_private_healing_records"](), [])
        self.assertFalse(self.namespace["save_private_healing_record"](
            "checkin", {"mood": "sad"}
        ))
        self.assertEqual(self.reads, [])
        self.assertEqual(self.writes, [])

    def test_invalid_record_types_and_oversized_payloads_are_rejected(self):
        self.assertFalse(self.namespace["save_private_healing_record"](
            "other", {"note": "not an allowed record"}
        ))
        self.assertFalse(self.namespace["save_private_healing_record"](
            "reflection", {"note": "x" * 21000}
        ))
        self.assertEqual(self.writes, [])

    def test_corrupted_ciphertext_is_skipped_without_exposing_content(self):
        connection = sqlite3.connect(self.database)
        connection.execute(
            """INSERT INTO personal_healing_entries
               (id, user_id, encrypted_content, created_at)
               VALUES (?, ?, ?, ?)""",
            ("bad-record", "account-A", "not-valid-ciphertext", "bad-date"),
        )
        connection.commit()
        connection.close()
        self.assertEqual(
            self.namespace["get_private_healing_records"](), []
        )

    def test_database_read_error_fails_closed(self):
        self.namespace["db_fetch_all"] = lambda *_args: (_ for _ in ()).throw(
            sqlite3.OperationalError("synthetic failure")
        )
        self.assertEqual(
            self.namespace["get_private_healing_records"](), []
        )


    def test_encryption_failure_does_not_write_a_healing_record(self):
        self.namespace["encrypt_private_data"] = lambda *_args: (_ for _ in ()).throw(
            ValueError("synthetic encryption failure")
        )
        self.assertFalse(self.namespace["save_private_healing_record"](
            "reflection", {"note": "must not be stored"}
        ))
        self.assertEqual(len(self.writes), 0)
        connection = sqlite3.connect(self.database)
        count = connection.execute(
            "SELECT COUNT(*) FROM personal_healing_entries"
        ).fetchone()[0]
        connection.close()
        self.assertEqual(count, 0)

    def test_database_write_failure_does_not_report_success(self):
        self.namespace["db_execute"] = lambda *_args: False
        self.assertFalse(self.namespace["save_private_healing_record"](
            "checkin", {"mood": "calm"}
        ))
        connection = sqlite3.connect(self.database)
        count = connection.execute(
            "SELECT COUNT(*) FROM personal_healing_entries"
        ).fetchone()[0]
        connection.close()
        self.assertEqual(count, 0)


    def test_record_owner_can_delete_only_their_private_record(self):
        self.assertTrue(self.namespace["save_private_healing_record"](
            "reflection", {"answer": "remove me"}
        ))
        record_id = self.namespace["get_private_healing_records"]()[0]["id"]
        self.assertTrue(
            self.namespace["delete_private_healing_record"](record_id)
        )
        self.assertEqual(self.namespace["get_private_healing_records"](), [])

    def test_database_delete_failure_preserves_private_record(self):
        self.assertTrue(self.namespace["save_private_healing_record"](
            "reflection", {"answer": "must remain if deletion fails"}
        ))
        record_id = self.namespace["get_private_healing_records"]()[0]["id"]
        self.namespace["db_execute"] = lambda *_args: False

        self.assertFalse(
            self.namespace["delete_private_healing_record"](record_id)
        )

        connection = sqlite3.connect(self.database)
        row = connection.execute(
            "SELECT user_id, encrypted_content FROM personal_healing_entries WHERE id = ?",
            (record_id,),
        ).fetchone()
        connection.close()
        self.assertIsNotNone(row)
        self.assertEqual(row[0], "account-A")
        self.assertNotIn("must remain if deletion fails", row[1])

    def test_another_account_cannot_delete_a_private_record(self):
        self.assertTrue(self.namespace["save_private_healing_record"](
            "checkin", {"mood": "calm"}
        ))
        record_id = self.namespace["get_private_healing_records"]()[0]["id"]
        self.switch_account("account-B")
        self.assertFalse(
            self.namespace["delete_private_healing_record"](record_id)
        )
        self.switch_account("account-A")
        self.assertEqual(len(self.namespace["get_private_healing_records"]()), 1)

    def test_locked_or_unauthenticated_user_cannot_delete_records(self):
        self.namespace["save_private_healing_record"](
            "reflection", {"answer": "keep private"}
        )
        record_id = self.namespace["get_private_healing_records"]()[0]["id"]
        self.master_key = None
        self.assertFalse(
            self.namespace["delete_private_healing_record"](record_id)
        )
        self.master_key = Fernet.generate_key()
        self.authenticated = False
        self.assertFalse(
            self.namespace["delete_private_healing_record"](record_id)
        )

    def test_invalid_record_identifiers_are_rejected_before_database_access(self):
        before_reads = len(self.reads)
        for invalid in ("", "not-an-id", "A" * 32, None, 123):
            self.assertFalse(
                self.namespace["delete_private_healing_record"](invalid)
            )
        self.assertEqual(len(self.reads), before_reads)


    def test_vault_lock_clears_decrypted_healing_and_private_session_material(self):
        sensitive_keys = (
            "private_master_key", "private_session_user_id",
            "private_session_auth_id", "healing_checkins",
            "healing_reflections", "healing_prompt_answer",
            "latest_self_reflection", "journal_entries", "ebook_chapters",
            "private_ask_ayna_messages", "ebook_pdf_export_bytes",
        )
        for key in sensitive_keys:
            self.session_state[key] = "synthetic-sensitive-value"
        self.session_state.private_unlocked = True
        self.session_state.private_last_activity = datetime.now()

        self.namespace["clear_private_session"]()

        self.assertFalse(self.session_state.private_unlocked)
        self.assertIsNone(self.session_state.private_last_activity)
        for key in sensitive_keys:
            with self.subTest(key=key):
                self.assertNotIn(key, self.session_state)

    def test_account_cleanup_clears_healing_and_account_scoped_caches(self):
        sensitive_keys = (
            "healing_checkins", "healing_reflections",
            "healing_prompt_answer", "latest_self_reflection",
            "private_ask_ayna_messages", "ai_messages",
            "photo_original", "photo_edited", "journal_entries",
            "ebook_pdf_export_bytes", "journal_unlock_pin",
        )
        for key in sensitive_keys:
            self.session_state[key] = "synthetic-sensitive-value"

        self.namespace["clear_account_scoped_session_data"]()

        for key in sensitive_keys:
            with self.subTest(key=key):
                self.assertNotIn(key, self.session_state)

    def test_session_cleanup_does_not_delete_persisted_encrypted_records(self):
        self.assertTrue(self.namespace["save_private_healing_record"](
            "reflection", {"answer": "persist after logout"}
        ))
        self.namespace["clear_private_session"]()
        self.namespace["clear_account_scoped_session_data"]()
        connection = sqlite3.connect(self.database)
        row = connection.execute(
            "SELECT encrypted_content FROM personal_healing_entries WHERE user_id = ?",
            ("account-A",),
        ).fetchone()
        connection.close()
        self.assertIsNotNone(row)
        self.assertNotIn("persist after logout", row[0])


if __name__ == "__main__":
    unittest.main()
