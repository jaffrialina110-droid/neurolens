"""Runtime tests for legacy Private Journal vault creation, unlock and recovery."""
import ast
import base64
import hashlib
import os
import re
import secrets
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

from cryptography.fernet import Fernet, InvalidToken
import binascii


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


class SessionState(dict):
    __getattr__ = dict.__getitem__

    def __setattr__(self, key, value):
        self[key] = value


class PrivateVaultRuntimeFlowTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database = os.path.join(self.temp_dir.name, "vault.sqlite3")
        self.session = SimpleNamespace(
            session_state=SessionState(
                authenticated=True,
                user_id="account-A",
                auth_session_id="auth-A",
                private_unlocked=False,
            ),
            error=lambda *_args, **_kwargs: None,
            warning=lambda *_args, **_kwargs: None,
        )
        self.audit_events = []

        def get_local_db():
            connection = sqlite3.connect(self.database, timeout=10)
            connection.row_factory = sqlite3.Row
            return connection

        def db_fetch_one(query, values=()):
            connection = get_local_db()
            try:
                row = connection.execute(query, values).fetchone()
                return dict(row) if row else None
            finally:
                connection.close()

        def db_fetch_all(query, values=()):
            connection = get_local_db()
            try:
                return [dict(row) for row in connection.execute(query, values).fetchall()]
            finally:
                connection.close()

        def db_execute(query, values=()):
            connection = get_local_db()
            try:
                connection.execute(query, values)
                connection.commit()
                return True
            except sqlite3.Error:
                connection.rollback()
                return False
            finally:
                connection.close()

        def hash_secret(value, salt=None):
            salt = salt or secrets.token_bytes(16)
            return salt.hex(), hashlib.sha256(salt + value.encode("utf-8")).hexdigest()

        def verify_secret(value, salt_hex, expected):
            try:
                salt = bytes.fromhex(salt_hex)
                actual = hashlib.sha256(salt + value.encode("utf-8")).hexdigest()
                return secrets.compare_digest(actual, expected)
            except (TypeError, ValueError):
                return False

        def derive_key(value, salt_hex):
            salt = bytes.fromhex(salt_hex)
            raw = hashlib.sha256(salt + value.encode("utf-8")).digest()
            return base64.urlsafe_b64encode(raw)

        self.namespace = {
            "require_login": lambda: self.session.session_state.get("authenticated") is True,
            "st": self.session,
            "Fernet": Fernet,
            "valid_private_pin": lambda value: isinstance(value, str) and re.fullmatch(r"[0-9]{6,12}", value) is not None,
            "valid_private_recovery_code": lambda value: isinstance(value, str) and 16 <= len(value) <= 200 and value.isprintable() and not any(c.isspace() for c in value),
            "hash_secret": hash_secret,
            "verify_secret": verify_secret,
            "derive_encryption_key": derive_key,
            "get_local_db": get_local_db,
            "db_fetch_one": db_fetch_one,
            "db_fetch_all": db_fetch_all,
            "db_execute": db_execute,
            "encrypt_private_data": lambda value, key: Fernet(key).encrypt(value.encode("utf-8")).decode("utf-8"),
            "decrypt_private_data": lambda value, key: Fernet(key).decrypt(value.encode("utf-8")).decode("utf-8"),
            "InvalidToken": InvalidToken,
            "binascii": binascii,
            "re": re,
            "private_timeout_seconds": lambda minutes: minutes * 60 if isinstance(minutes, (int, float)) and minutes > 0 else None,
            "private_session_expired": lambda elapsed, timeout: elapsed >= timeout if isinstance(elapsed, (int, float)) and isinstance(timeout, (int, float)) and elapsed >= 0 and timeout > 0 else True,
            "create_audit_log": lambda user_id, event: self.audit_events.append((user_id, event)),
            "clear_private_session": None,
            "datetime": datetime,
            "timedelta": timedelta,
            "sqlite3": sqlite3,
            "secrets": secrets,
            "base64": base64,
        }

        connection = get_local_db()
        connection.executescript("""
            CREATE TABLE users (
                id TEXT PRIMARY KEY,
                session_generation INTEGER NOT NULL DEFAULT 0
            );
            INSERT INTO users (id, session_generation) VALUES ('account-A', 0);
            CREATE TABLE journal_vault (
                user_id TEXT PRIMARY KEY,
                pin_salt TEXT NOT NULL,
                pin_hash TEXT NOT NULL,
                recovery_salt TEXT NOT NULL,
                recovery_hash TEXT NOT NULL,
                pin_wrapped_key TEXT NOT NULL,
                recovery_wrapped_key TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE journal_entries (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                encrypted_content TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE private_vault_lockouts (
                user_id TEXT PRIMARY KEY,
                failed_attempts INTEGER NOT NULL,
                locked_until TEXT,
                updated_at TEXT NOT NULL
            );
        """)
        connection.commit()
        connection.close()

        names = (
            "clear_private_session",
            "clear_account_scoped_session_data",
            "create_private_vault",
            "verify_private_vault_pin_attempt",
            "unlock_private_vault",
            "verify_and_recover_private_vault_pin",
            "recover_private_vault",
            "private_session_active",
            "private_session_master_key",
            "encrypt_private_data",
            "decrypt_private_data",
            "save_private_journal_entry",
            "get_private_journal_entries",
            "delete_private_journal_entry",
        )
        exec(extract_functions(names), self.namespace)

    def tearDown(self):
        self.temp_dir.cleanup()

    def vault_row(self):
        return self.namespace["db_fetch_one"](
            "SELECT * FROM journal_vault WHERE user_id = ?", ("account-A",)
        )

    def test_account_cleanup_removes_recovery_code_and_private_credentials(self):
        state = self.session.session_state
        state.update({
            "private_new_recovery_code": "one-time-secret",
            "journal_recovery_code": "old-secret",
            "journal_recovery_new_pin": "123456",
            "journal_unlock_pin": "654321",
            "ebook_unlock_pin": "111111",
            "private_ask_ayna_gemini_consent": True,
            "journal_entries": [{"content": "private"}],
            "ai_messages": [{"content": "private chat"}],
        })
        self.namespace["clear_account_scoped_session_data"]()
        for key in (
            "private_new_recovery_code",
            "journal_recovery_code",
            "journal_recovery_new_pin",
            "journal_unlock_pin",
            "ebook_unlock_pin",
            "private_ask_ayna_gemini_consent",
            "journal_entries",
            "ai_messages",
        ):
            with self.subTest(key=key):
                self.assertNotIn(key, state)

    def test_private_lock_also_discards_transient_recovery_code(self):
        state = self.session.session_state
        state["private_new_recovery_code"] = "one-time-secret"
        state["journal_recovery_code"] = "old-secret"
        state["journal_recovery_new_pin"] = "123456"
        state["journal_unlock_pin"] = "654321"
        self.namespace["clear_private_session"]()
        for key in (
            "private_new_recovery_code",
            "journal_recovery_code",
            "journal_recovery_new_pin",
            "journal_unlock_pin",
        ):
            with self.subTest(key=key):
                self.assertNotIn(key, state)

    def test_lock_clears_decrypted_private_and_healing_caches(self):
        state = self.session.session_state
        state.update({
            "private_unlocked": True,
            "private_master_key": "synthetic-key",
            "journal_entries": [{"content": "decrypted journal"}],
            "ebook_chapters": [{"content": "private chapter"}],
            "private_ask_ayna_messages": [{"content": "private conversation"}],
            "private_ask_ayna_conversation_id": "private-conversation",
            "private_ask_ayna_input": "private draft",
            "private_ask_ayna_history_selector": "private-conversation",
            "private_ask_ayna_gemini_consent": True,
            "healing_reflections": [{"answer": "private reflection"}],
            "ebook_pdf_export_bytes": b"private pdf",
        })

        self.namespace["clear_private_session"]()

        self.assertFalse(state["private_unlocked"])
        for key in (
            "private_master_key",
            "journal_entries",
            "ebook_chapters",
            "private_ask_ayna_messages",
            "private_ask_ayna_conversation_id",
            "private_ask_ayna_input",
            "private_ask_ayna_history_selector",
            "private_ask_ayna_gemini_consent",
            "healing_reflections",
            "ebook_pdf_export_bytes",
        ):
            with self.subTest(key=key):
                self.assertNotIn(key, state)

    def test_creation_persists_wrapped_keys_and_hashed_secrets_not_plaintext(self):
        ok, message, recovery_code = self.namespace["create_private_vault"]("482691")
        self.assertTrue(ok, message)
        self.assertTrue(recovery_code)
        row = self.vault_row()
        self.assertNotEqual(row["pin_hash"], "482691")
        self.assertNotEqual(row["recovery_hash"], recovery_code)
        self.assertNotEqual(row["pin_wrapped_key"], row["recovery_wrapped_key"])
        self.assertNotIn("482691", str(row))
        self.assertNotIn(recovery_code, str(row))
        self.assertFalse(self.namespace["create_private_vault"]("482691")[0])

    def test_invalid_pin_does_not_create_vault(self):
        result = self.namespace["create_private_vault"]("12ab")
        self.assertFalse(result[0])
        self.assertIsNone(self.vault_row())

    def test_correct_pin_unlocks_and_binds_key_to_user_and_auth_session(self):
        ok, _, recovery_code = self.namespace["create_private_vault"]("482691")
        self.assertTrue(ok)
        row = self.vault_row()
        expected_master = Fernet(
            self.namespace["derive_encryption_key"]("482691", row["pin_salt"])
        ).decrypt(row["pin_wrapped_key"].encode("utf-8"))

        self.session.session_state["ebook_unlock_pin"] = "482691"
        self.assertTrue(self.namespace["unlock_private_vault"]("482691"))
        state = self.session.session_state
        self.assertNotIn("ebook_unlock_pin", state)
        self.assertTrue(state["private_unlocked"])
        self.assertEqual(state["private_session_user_id"], "account-A")
        self.assertEqual(state["private_session_auth_id"], "auth-A")
        self.assertEqual(
            base64.urlsafe_b64decode(state["private_master_key"].encode("utf-8")),
            expected_master,
        )
        self.assertTrue(recovery_code)

    def test_wrong_pin_fails_and_records_persistent_attempt(self):
        self.namespace["create_private_vault"]("482691")
        self.assertFalse(self.namespace["unlock_private_vault"]("111111"))
        lockout = self.namespace["db_fetch_one"](
            "SELECT failed_attempts FROM private_vault_lockouts WHERE user_id = ?",
            ("account-A",),
        )
        self.assertEqual(lockout["failed_attempts"], 1)
        self.assertFalse(self.session.session_state.get("private_unlocked", False))

    def test_failed_unlock_attempt_clears_an_existing_private_session(self):
        self.namespace["create_private_vault"]("482691")
        self.assertTrue(self.namespace["unlock_private_vault"]("482691"))
        state = self.session.session_state
        state["journal_entries"] = [{"content": "cached private entry"}]
        self.assertFalse(self.namespace["unlock_private_vault"]("111111"))
        self.assertFalse(state.get("private_unlocked", False))
        for key in (
            "private_master_key",
            "private_session_user_id",
            "private_session_auth_id",
            "journal_entries",
        ):
            self.assertNotIn(key, state)

    def test_unlock_after_login_expiry_clears_existing_private_session(self):
        self.namespace["create_private_vault"]("482691")
        self.assertTrue(self.namespace["unlock_private_vault"]("482691"))
        self.session.session_state["authenticated"] = False
        self.assertFalse(self.namespace["unlock_private_vault"]("482691"))
        self.assertFalse(self.session.session_state.get("private_unlocked", False))
        self.assertNotIn("private_master_key", self.session.session_state)

    def test_corrupt_wrapped_key_fails_without_unlocking(self):
        self.namespace["create_private_vault"]("482691")
        self.namespace["db_execute"](
            "UPDATE journal_vault SET pin_wrapped_key = ? WHERE user_id = ?",
            ("corrupted-token", "account-A"),
        )
        self.assertFalse(self.namespace["unlock_private_vault"]("482691"))
        self.assertFalse(self.session.session_state.get("private_unlocked", False))
        self.assertNotIn("private_master_key", self.session.session_state)

    def test_recovery_changes_pin_but_preserves_original_master_key(self):
        created, _, recovery_code = self.namespace["create_private_vault"]("482691")
        self.assertTrue(created)
        old_row = self.vault_row()
        master_key = Fernet(
            self.namespace["derive_encryption_key"]("482691", old_row["pin_salt"])
        ).decrypt(old_row["pin_wrapped_key"].encode("utf-8"))
        self.namespace["db_execute"](
            """
            INSERT INTO private_vault_lockouts
            (user_id, failed_attempts, locked_until, updated_at)
            VALUES (?, ?, ?, ?)
            """,
            ("account-A", 3, None, datetime.now().isoformat()),
        )

        ok, message = self.namespace["recover_private_vault"](recovery_code, "935172")
        self.assertTrue(ok, message)
        replacement_recovery_code = self.session.session_state.pop(
            "private_new_recovery_code"
        )
        self.assertNotEqual(replacement_recovery_code, recovery_code)
        generation = self.namespace["db_fetch_one"](
            "SELECT session_generation FROM users WHERE id = ?",
            ("account-A",),
        )
        self.assertEqual(generation["session_generation"], 1)
        self.assertIsNone(
            self.namespace["db_fetch_one"](
                "SELECT user_id FROM private_vault_lockouts WHERE user_id = ?",
                ("account-A",),
            )
        )
        updated = self.vault_row()
        recovered_master = Fernet(
            self.namespace["derive_encryption_key"](replacement_recovery_code, updated["recovery_salt"])
        ).decrypt(updated["recovery_wrapped_key"].encode("utf-8"))
        self.assertEqual(recovered_master, master_key)
        self.assertFalse(self.namespace["unlock_private_vault"]("482691"))
        self.assertTrue(self.namespace["unlock_private_vault"]("935172"))
        self.assertEqual(
            base64.urlsafe_b64decode(
                self.session.session_state["private_master_key"].encode("utf-8")
            ),
            master_key,
        )

    def test_unlock_fails_closed_when_atomic_lockout_reset_fails(self):
        self.namespace["create_private_vault"]("482691")
        self.namespace["db_execute"](
            """
            INSERT INTO private_vault_lockouts
            (user_id, failed_attempts, locked_until, updated_at)
            VALUES (?, ?, ?, ?)
            """,
            ("account-A", 2, None, datetime.now().isoformat()),
        )
        connection = self.namespace["get_local_db"]()
        connection.execute("""
            CREATE TRIGGER reject_unlock_lockout_reset
            BEFORE DELETE ON private_vault_lockouts
            BEGIN SELECT RAISE(ABORT, 'simulated lockout reset failure'); END;
        """)
        connection.commit()
        connection.close()

        self.assertFalse(self.namespace["unlock_private_vault"]("482691"))
        state = self.session.session_state
        self.assertFalse(state.get("private_unlocked", False))
        self.assertNotIn("private_master_key", state)
        self.assertNotIn("private_session_user_id", state)
        self.assertNotIn("private_session_auth_id", state)
        self.assertNotIn(
            ("account-A", "private_vault_unlocked"),
            self.audit_events,
        )

    def test_concurrent_wrong_pin_attempts_enforce_five_attempt_lockout(self):
        from concurrent.futures import ThreadPoolExecutor

        self.namespace["create_private_vault"]("482691")

        def attempt(_index):
            return self.namespace["verify_private_vault_pin_attempt"](
                "account-A", "111111", datetime.now()
            )[0]

        with ThreadPoolExecutor(max_workers=10) as executor:
            results = list(executor.map(attempt, range(10)))

        lockout = self.namespace["db_fetch_one"](
            "SELECT failed_attempts, locked_until FROM private_vault_lockouts WHERE user_id = ?",
            ("account-A",),
        )
        self.assertEqual(lockout["failed_attempts"], 5)
        self.assertIsNotNone(lockout["locked_until"])
        self.assertEqual(results.count("incorrect"), 4)
        self.assertEqual(results.count("locked"), 6)
        self.assertFalse(self.session.session_state.get("private_unlocked", False))

    def test_correct_pin_is_blocked_after_concurrent_failures_reach_threshold(self):
        self.namespace["create_private_vault"]("482691")
        for _ in range(5):
            status, _ = self.namespace["verify_private_vault_pin_attempt"](
                "account-A", "111111", datetime.now()
            )
        self.assertEqual(status, "locked")
        status, vault = self.namespace["verify_private_vault_pin_attempt"](
            "account-A", "482691", datetime.now()
        )
        self.assertEqual(status, "locked")
        self.assertIsNone(vault)


    def test_concurrent_wrong_recovery_codes_enforce_shared_lockout(self):
        from concurrent.futures import ThreadPoolExecutor

        self.namespace["create_private_vault"]("482691")

        def attempt(_index):
            return self.namespace["verify_and_recover_private_vault_pin"](
                "account-A", "invalid-recovery-code", "935172", datetime.now()
            )

        with ThreadPoolExecutor(max_workers=10) as executor:
            results = list(executor.map(attempt, range(10)))

        lockout = self.namespace["db_fetch_one"](
            "SELECT failed_attempts, locked_until FROM private_vault_lockouts WHERE user_id = ?",
            ("account-A",),
        )
        self.assertEqual(lockout["failed_attempts"], 5)
        self.assertIsNotNone(lockout["locked_until"])
        self.assertEqual(results.count("incorrect"), 4)
        self.assertEqual(results.count("locked"), 6)
        self.assertFalse(self.namespace["unlock_private_vault"]("482691"))

    def test_correct_recovery_code_is_blocked_after_failed_attempt_threshold(self):
        _, _, recovery_code = self.namespace["create_private_vault"]("482691")
        for _ in range(5):
            status = self.namespace["verify_and_recover_private_vault_pin"](
                "account-A", "invalid-recovery-code", "935172", datetime.now()
            )
        self.assertEqual(status, "locked")
        self.assertEqual(
            self.namespace["verify_and_recover_private_vault_pin"](
                "account-A", recovery_code, "935172", datetime.now()
            ),
            "locked",
        )
        self.assertFalse(self.namespace["unlock_private_vault"]("482691"))

    def test_concurrent_reuse_of_recovery_code_succeeds_only_once(self):
        from concurrent.futures import ThreadPoolExecutor

        _, _, recovery_code = self.namespace["create_private_vault"]("482691")

        def attempt(_index):
            return self.namespace["verify_and_recover_private_vault_pin"](
                "account-A",
                recovery_code,
                "935172",
                datetime.now(),
                return_recovery_code=True,
            )

        with ThreadPoolExecutor(max_workers=10) as executor:
            results = list(executor.map(attempt, range(10)))

        changed = [result for result in results if isinstance(result, tuple) and result[0] == "changed"]
        self.assertEqual(len(changed), 1)
        self.assertTrue(changed[0][1])
        self.assertEqual(results.count("incorrect"), 4)
        self.assertEqual(results.count("locked"), 5)

        generation = self.namespace["db_fetch_one"](
            "SELECT session_generation FROM users WHERE id = ?",
            ("account-A",),
        )
        self.assertEqual(generation["session_generation"], 1)

        row = self.vault_row()
        self.assertFalse(self.namespace["verify_secret"](
            recovery_code, row["recovery_salt"], row["recovery_hash"]
        ))
        self.assertTrue(self.namespace["verify_secret"](
            changed[0][1], row["recovery_salt"], row["recovery_hash"]
        ))

    def test_successful_recovery_rotates_and_consumes_recovery_code(self):
        created, _, old_code = self.namespace["create_private_vault"]("482691")
        self.assertTrue(created)
        result = self.namespace["verify_and_recover_private_vault_pin"](
            "account-A", old_code, "935172", datetime.now(),
            return_recovery_code=True
        )
        self.assertIsInstance(result, tuple)
        self.assertEqual(result[0], "changed")
        new_code = result[1]
        self.assertTrue(new_code)
        self.assertNotEqual(new_code, old_code)

        self.assertEqual(
            self.namespace["verify_and_recover_private_vault_pin"](
                "account-A", old_code, "123987"
            ),
            "incorrect",
        )
        row = self.vault_row()
        self.assertTrue(self.namespace["verify_secret"](
            new_code, row["recovery_salt"], row["recovery_hash"]
        ))
        recovered_master = Fernet(
            self.namespace["derive_encryption_key"](
                new_code, row["recovery_salt"]
            )
        ).decrypt(row["recovery_wrapped_key"].encode("utf-8"))
        self.assertEqual(len(base64.urlsafe_b64decode(recovered_master)), 32)

    def test_recovery_code_rotation_rolls_back_if_session_generation_update_fails(self):
        _, _, old_code = self.namespace["create_private_vault"]("482691")
        before = self.vault_row()
        connection = self.namespace["get_local_db"]()
        connection.execute("""
            CREATE TRIGGER reject_session_generation_update
            BEFORE UPDATE OF session_generation ON users
            BEGIN SELECT RAISE(ABORT, 'simulated generation update failure'); END;
        """)
        connection.commit()
        connection.close()

        result = self.namespace["verify_and_recover_private_vault_pin"](
            "account-A", old_code, "935172", datetime.now(),
            return_recovery_code=True
        )
        self.assertEqual(result, "error")
        after = self.vault_row()
        for field in (
            "pin_salt", "pin_hash", "pin_wrapped_key",
            "recovery_salt", "recovery_hash", "recovery_wrapped_key"
        ):
            self.assertEqual(after[field], before[field])

    def test_invalid_recovery_code_does_not_change_pin_material(self):
        _, _, recovery_code = self.namespace["create_private_vault"]("482691")
        before = self.vault_row()
        ok, _ = self.namespace["recover_private_vault"]("wrong-recovery-code", "935172")
        after = self.vault_row()
        self.assertFalse(ok)
        self.assertEqual(after["pin_salt"], before["pin_salt"])
        self.assertEqual(after["pin_hash"], before["pin_hash"])
        self.assertEqual(after["pin_wrapped_key"], before["pin_wrapped_key"])
        self.assertTrue(recovery_code)

    def test_recovery_database_failure_rolls_back_and_keeps_session_state(self):
        _, _, recovery_code = self.namespace["create_private_vault"]("482691")
        before = self.vault_row()
        state = self.session.session_state
        state["private_unlocked"] = True
        state["private_master_key"] = "still-present"
        state["private_session_user_id"] = "account-A"
        state["private_session_auth_id"] = "auth-A"
        connection = self.namespace["get_local_db"]()
        connection.execute("""
            CREATE TRIGGER reject_pin_update
            BEFORE UPDATE OF pin_salt, pin_hash, pin_wrapped_key ON journal_vault
            BEGIN SELECT RAISE(ABORT, 'simulated update rejection'); END;
        """)
        connection.commit()
        connection.close()

        ok, _ = self.namespace["recover_private_vault"](recovery_code, "935172")
        after = self.vault_row()
        self.assertFalse(ok)
        self.assertEqual(after["pin_salt"], before["pin_salt"])
        self.assertEqual(after["pin_hash"], before["pin_hash"])
        self.assertEqual(after["pin_wrapped_key"], before["pin_wrapped_key"])
        self.assertTrue(state["private_unlocked"])
        self.assertEqual(state["private_master_key"], "still-present")


    def test_recovery_lockout_reset_failure_rolls_back_pin_update(self):
        _, _, recovery_code = self.namespace["create_private_vault"]("482691")
        before = self.vault_row()
        self.namespace["db_execute"](
            """
            INSERT INTO private_vault_lockouts
            (user_id, failed_attempts, locked_until, updated_at)
            VALUES (?, ?, ?, ?)
            """,
            ("account-A", 2, None, datetime.now().isoformat()),
        )
        connection = self.namespace["get_local_db"]()
        connection.execute("""
            CREATE TRIGGER reject_lockout_reset
            BEFORE DELETE ON private_vault_lockouts
            BEGIN SELECT RAISE(ABORT, 'simulated lockout reset failure'); END;
        """)
        connection.commit()
        connection.close()

        ok, message = self.namespace["recover_private_vault"](
            recovery_code, "935172"
        )
        after = self.vault_row()
        lockout = self.namespace["db_fetch_one"](
            "SELECT failed_attempts FROM private_vault_lockouts WHERE user_id = ?",
            ("account-A",),
        )
        self.assertFalse(ok)
        self.assertEqual(message, "PIN could not be changed. Please try again.")
        self.assertEqual(after["pin_salt"], before["pin_salt"])
        self.assertEqual(after["pin_hash"], before["pin_hash"])
        self.assertEqual(after["pin_wrapped_key"], before["pin_wrapped_key"])
        self.assertEqual(lockout["failed_attempts"], 2)

    def test_complete_journal_lifecycle_survives_pin_recovery(self):
        created, _, recovery_code = self.namespace["create_private_vault"]("482691")
        self.assertTrue(created)

        self.assertTrue(self.namespace["unlock_private_vault"]("482691"))
        note = "Private reflection: attention and memory felt clearer today."
        self.assertTrue(self.namespace["save_private_journal_entry"](note))

        connection = self.namespace["get_local_db"]()
        try:
            stored = connection.execute(
                "SELECT id, encrypted_content FROM journal_entries WHERE user_id = ?",
                ("account-A",),
            ).fetchone()
        finally:
            connection.close()
        self.assertIsNotNone(stored)
        self.assertNotEqual(stored["encrypted_content"], note)
        self.assertNotIn(note, stored["encrypted_content"])

        entries = self.namespace["get_private_journal_entries"]()
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["content"], note)
        entry_id = entries[0]["id"]

        recovered, message = self.namespace["recover_private_vault"](
            recovery_code, "935172"
        )
        self.assertTrue(recovered, message)
        self.assertFalse(self.session.session_state.get("private_unlocked", False))
        self.assertNotIn("private_master_key", self.session.session_state)
        self.assertEqual(self.namespace["get_private_journal_entries"](), [])

        self.assertFalse(self.namespace["unlock_private_vault"]("482691"))
        self.assertTrue(self.namespace["unlock_private_vault"]("935172"))
        after_recovery = self.namespace["get_private_journal_entries"]()
        self.assertEqual(len(after_recovery), 1)
        self.assertEqual(after_recovery[0]["content"], note)

        self.assertTrue(self.namespace["delete_private_journal_entry"](entry_id))
        self.assertEqual(self.namespace["get_private_journal_entries"](), [])
        remaining = self.namespace["db_fetch_one"](
            "SELECT id FROM journal_entries WHERE user_id = ?",
            ("account-A",),
        )
        self.assertIsNone(remaining)


    def test_fifth_incorrect_pin_locks_vault_and_successful_unlock_resets_lockout(self):
        self.namespace["create_private_vault"]("482691")

        for attempt in range(5):
            self.assertFalse(self.namespace["unlock_private_vault"]("111111"))

        lockout = self.namespace["db_fetch_one"](
            "SELECT failed_attempts, locked_until FROM private_vault_lockouts WHERE user_id = ?",
            ("account-A",),
        )
        self.assertEqual(lockout["failed_attempts"], 5)
        self.assertIsNotNone(lockout["locked_until"])
        self.assertFalse(self.namespace["unlock_private_vault"]("482691"))
        self.assertFalse(self.session.session_state.get("private_unlocked", False))

        # Simulate the five-minute lockout period having elapsed.
        self.namespace["db_execute"](
            "UPDATE private_vault_lockouts SET locked_until = ? WHERE user_id = ?",
            ((datetime.now() - timedelta(seconds=1)).isoformat(), "account-A"),
        )
        self.assertTrue(self.namespace["unlock_private_vault"]("482691"))
        self.assertIsNone(
            self.namespace["db_fetch_one"](
                "SELECT user_id FROM private_vault_lockouts WHERE user_id = ?",
                ("account-A",),
            )
        )

    def test_pin_and_recovery_failures_share_the_same_persistent_lockout(self):
        _, _, recovery_code = self.namespace["create_private_vault"]("482691")

        for _ in range(4):
            self.assertFalse(self.namespace["unlock_private_vault"]("111111"))

        ok, message = self.namespace["recover_private_vault"](
            "wrong-recovery-code", "935172"
        )
        self.assertFalse(ok)
        self.assertIn("locked", message.lower())

        lockout = self.namespace["db_fetch_one"](
            "SELECT failed_attempts, locked_until FROM private_vault_lockouts WHERE user_id = ?",
            ("account-A",),
        )
        self.assertEqual(lockout["failed_attempts"], 5)
        self.assertIsNotNone(lockout["locked_until"])

        before = self.vault_row()
        ok, message = self.namespace["recover_private_vault"](
            recovery_code, "935172"
        )
        self.assertFalse(ok)
        self.assertIn("locked", message.lower())
        after = self.vault_row()
        self.assertEqual(after["pin_salt"], before["pin_salt"])
        self.assertEqual(after["pin_hash"], before["pin_hash"])
        self.assertFalse(self.namespace["unlock_private_vault"]("482691"))
        self.assertFalse(self.session.session_state.get("private_unlocked", False))

    def _seed_unlocked_private_session(self, *, last_activity=None):
        state = self.session.session_state
        state.update({
            "authenticated": True,
            "user_id": "account-A",
            "auth_session_id": "auth-A",
            "private_unlocked": True,
            "private_last_activity": last_activity or datetime.now(),
            "private_session_user_id": "account-A",
            "private_session_auth_id": "auth-A",
            "private_master_key": base64.urlsafe_b64encode(Fernet.generate_key()).decode("ascii"),
        })
        return state

    def test_clear_private_session_removes_all_unlock_material(self):
        state = self._seed_unlocked_private_session()
        state["ebook_unlock_pin"] = "482691"
        self.namespace["clear_private_session"]()
        self.assertFalse(state["private_unlocked"])
        self.assertNotIn("ebook_unlock_pin", state)
        self.assertIsNone(state["private_last_activity"])
        for key in (
            "private_master_key",
            "private_session_user_id",
            "private_session_auth_id",
        ):
            self.assertNotIn(key, state)

    def test_private_session_unauthenticated_state_clears_all_unlock_material(self):
        state = self._seed_unlocked_private_session()
        state["authenticated"] = False
        self.assertFalse(self.namespace["private_session_active"]())
        self.assertFalse(state["private_unlocked"])
        for key in (
            "private_master_key",
            "private_session_user_id",
            "private_session_auth_id",
        ):
            self.assertNotIn(key, state)

    def test_private_session_account_mismatch_clears_master_key(self):
        state = self._seed_unlocked_private_session()
        state["user_id"] = "account-B"
        self.assertFalse(self.namespace["private_session_active"]())
        self.assertFalse(state["private_unlocked"])
        self.assertNotIn("private_master_key", state)
        self.assertNotIn("private_session_user_id", state)
        self.assertNotIn("private_session_auth_id", state)

    def test_private_session_auth_rotation_clears_master_key(self):
        state = self._seed_unlocked_private_session()
        state["auth_session_id"] = "auth-B"
        self.assertFalse(self.namespace["private_session_active"]())
        self.assertFalse(state["private_unlocked"])
        self.assertNotIn("private_master_key", state)
        self.assertNotIn("private_session_user_id", state)
        self.assertNotIn("private_session_auth_id", state)

    def test_private_session_timeout_clears_master_key_at_boundary(self):
        state = self._seed_unlocked_private_session(
            last_activity=datetime.now() - timedelta(minutes=10)
        )
        self.assertFalse(self.namespace["private_session_active"]())
        self.assertFalse(state["private_unlocked"])
        self.assertNotIn("private_master_key", state)
        self.assertNotIn("private_session_user_id", state)
        self.assertNotIn("private_session_auth_id", state)

    def test_private_session_clock_rollback_clears_master_key(self):
        state = self._seed_unlocked_private_session(
            last_activity=datetime.now() + timedelta(seconds=5)
        )
        self.assertFalse(self.namespace["private_session_active"]())
        self.assertFalse(state["private_unlocked"])
        self.assertNotIn("private_master_key", state)

    def test_private_session_missing_master_key_fails_closed(self):
        state = self._seed_unlocked_private_session()
        state.pop("private_master_key")
        self.assertFalse(self.namespace["private_session_active"]())
        self.assertFalse(state["private_unlocked"])
        self.assertNotIn("private_session_user_id", state)


    def test_private_master_key_access_revalidates_authoritative_login(self):
        state = self._seed_unlocked_private_session()
        state["journal_entries"] = [{"content": "decrypted private text"}]
        checks = []

        def revoked_login():
            checks.append("checked")
            return False

        self.namespace["require_login"] = revoked_login
        self.assertIsNone(self.namespace["private_session_master_key"]())
        self.assertEqual(checks, ["checked"])
        self.assertFalse(state["private_unlocked"])
        for key in (
            "private_master_key",
            "private_session_user_id",
            "private_session_auth_id",
            "journal_entries",
        ):
            self.assertNotIn(key, state)

    def test_private_master_key_access_returns_key_only_after_login_revalidation(self):
        state = self._seed_unlocked_private_session()
        expected = base64.urlsafe_b64decode(state["private_master_key"].encode("ascii"))
        checks = []
        self.namespace["require_login"] = lambda: checks.append("checked") or True
        self.assertEqual(self.namespace["private_session_master_key"](), expected)
        self.assertEqual(checks, ["checked"])
        self.assertTrue(state["private_unlocked"])


    def test_private_master_key_access_clears_session_when_login_revalidation_raises(self):
        state = self._seed_unlocked_private_session()
        state["journal_entries"] = [{"content": "private text"}]
        checks = []

        def broken_login():
            checks.append("checked")
            raise RuntimeError("authoritative session store unavailable")

        self.namespace["require_login"] = broken_login
        self.assertIsNone(self.namespace["private_session_master_key"]())
        self.assertEqual(checks, ["checked"])
        self.assertFalse(state["private_unlocked"])
        self.assertNotIn("private_master_key", state)
        self.assertNotIn("journal_entries", state)

    def test_private_master_key_access_rejects_malformed_fernet_key_and_clears_session(self):
        state = self._seed_unlocked_private_session()
        state["private_master_key"] = "not-a-valid-fernet-key"
        self.namespace["require_login"] = lambda: True
        self.assertIsNone(self.namespace["private_session_master_key"]())
        self.assertFalse(state["private_unlocked"])
        self.assertNotIn("private_master_key", state)


    def test_private_session_timeout_clears_all_private_caches_and_gemini_consent(self):
        state = self._seed_unlocked_private_session(
            last_activity=datetime.now() - timedelta(minutes=10)
        )
        state.update({
            "journal_entries": [{"content": "private journal"}],
            "ebook_chapters": [{"content": "private chapter"}],
            "private_ask_ayna_messages": [{"content": "private chat"}],
            "private_ask_ayna_conversation_id": "conversation-A",
            "private_ask_ayna_input": "unsent private draft",
            "private_ask_ayna_history_selector": "conversation-A",
            "private_ask_ayna_gemini_consent": True,
            "healing_checkins": [{"answer": "private check-in"}],
            "healing_reflections": [{"answer": "private reflection"}],
            "healing_prompt_answer": "private answer",
            "latest_self_reflection": "private reflection",
            "ebook_pdf_export_bytes": b"private export",
        })

        self.assertFalse(self.namespace["private_session_active"]())
        self.assertFalse(state["private_unlocked"])
        for key in (
            "private_master_key",
            "private_session_user_id",
            "private_session_auth_id",
            "journal_entries",
            "ebook_chapters",
            "private_ask_ayna_messages",
            "private_ask_ayna_conversation_id",
            "private_ask_ayna_input",
            "private_ask_ayna_history_selector",
            "private_ask_ayna_gemini_consent",
            "healing_checkins",
            "healing_reflections",
            "healing_prompt_answer",
            "latest_self_reflection",
            "ebook_pdf_export_bytes",
        ):
            with self.subTest(key=key):
                self.assertNotIn(key, state)


if __name__ == "__main__":
    unittest.main()
