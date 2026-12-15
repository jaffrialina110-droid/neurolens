"""Runtime isolation tests for encrypted Private Ask Ayna storage."""

import os
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from cryptography.fernet import Fernet

from modules.private_ask_ayna_store import SqlitePrivateAskAynaStore


class PrivateAskAynaStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.temp.name, "private_ai.sqlite3")
        self.user_id = "account-A"
        self.key = Fernet.generate_key()
        self.authenticated = True
        self.unlocked = True

        connection = self.connect()
        connection.execute(
            "CREATE TABLE users (id TEXT PRIMARY KEY)"
        )
        connection.executemany(
            "INSERT INTO users(id) VALUES (?)",
            [("account-A",), ("account-B",)],
        )
        connection.commit()
        connection.close()

        self.store = self.make_store()
        self.store.initialize_schema()

    def tearDown(self):
        self.temp.cleanup()

    def connect(self):
        connection = sqlite3.connect(self.path)
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def make_store(self):
        def identity():
            return self.user_id if self.authenticated else None

        def key_provider():
            return self.key if self.unlocked else None

        def encrypt(value, key):
            return Fernet(key).encrypt(value.encode("utf-8")).decode("ascii")

        def decrypt(value, key):
            return Fernet(key).decrypt(value.encode("ascii")).decode("utf-8")

        return SqlitePrivateAskAynaStore(
            connection_factory=self.connect,
            authenticated_user_id=identity,
            private_key_provider=key_provider,
            encrypt=encrypt,
            decrypt=decrypt,
        )

    def test_construction_does_not_create_database_table(self):
        untouched_path = os.path.join(self.temp.name, "untouched.sqlite3")
        untouched_connection = sqlite3.connect(untouched_path)
        untouched_connection.execute("CREATE TABLE users (id TEXT PRIMARY KEY)")
        untouched_connection.commit()
        untouched_connection.close()

        untouched_store = SqlitePrivateAskAynaStore(
            connection_factory=lambda: sqlite3.connect(untouched_path),
            authenticated_user_id=lambda: "account-A",
            private_key_provider=lambda: self.key,
            encrypt=lambda value, key: Fernet(key).encrypt(value.encode()).decode(),
            decrypt=lambda value, key: Fernet(key).decrypt(value.encode()).decode(),
        )
        # Constructing the adapter must not implicitly mutate any database.
        connection = sqlite3.connect(untouched_path)
        names = {
            row[0] for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        connection.close()
        self.assertNotIn("private_ask_ayna_messages", names)
        self.assertNotIn("private_ask_ayna_conversations", names)

    def test_conversation_header_is_persisted_and_owner_scoped(self):
        conversation = self.store.create_conversation_id()
        self.assertIsNotNone(conversation)
        self.assertEqual(self.store.list_conversations()[0]["id"], conversation)
        self.assertTrue(self.store.append_message(conversation, "user", "My private question"))
        self.assertTrue(self.store.append_message(conversation, "assistant", "A private answer"))
        self.assertEqual(len(self.store.list_conversations()), 1)

        self.user_id = "account-B"
        self.assertEqual(self.store.list_conversations(), [])
        self.assertFalse(self.store.append_message(conversation, "user", "Intrusion"))
        self.user_id = "account-A"
        self.assertEqual(len(self.store.load_messages(conversation)), 2)

    def test_message_content_is_encrypted_at_rest_and_decrypts_for_owner(self):
        conversation = self.store.create_conversation_id()
        secret = "A private recovery reflection"
        self.assertTrue(self.store.append_message(conversation, "user", secret))
        messages = self.store.load_messages(conversation)
        self.assertEqual(messages[0]["content"], secret)

        connection = self.connect()
        row = connection.execute(
            "SELECT encrypted_content FROM private_ask_ayna_messages"
        ).fetchone()
        connection.close()
        self.assertIsNotNone(row)
        self.assertNotIn(secret, row[0])

    def test_tampered_ciphertext_is_skipped_without_hiding_valid_messages(self):
        conversation = self.store.create_conversation_id()
        self.assertTrue(
            self.store.append_message(conversation, "user", "Corrupted private question")
        )
        self.assertTrue(
            self.store.append_message(conversation, "assistant", "Valid private answer")
        )

        connection = self.connect()
        try:
            first_message_id = connection.execute(
                """
                SELECT id FROM private_ask_ayna_messages
                WHERE user_id = ? AND conversation_id = ? AND role = 'user'
                """,
                (self.user_id, conversation),
            ).fetchone()[0]
            connection.execute(
                """
                UPDATE private_ask_ayna_messages
                SET encrypted_content = ?
                WHERE id = ? AND user_id = ?
                """,
                ("not-a-valid-fernet-token", first_message_id, self.user_id),
            )
            connection.commit()
        finally:
            connection.close()

        messages = self.store.load_messages(conversation)
        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0]["role"], "assistant")
        self.assertEqual(messages[0]["content"], "Valid private answer")
        self.assertNotIn(
            "Corrupted private question",
            [message["content"] for message in messages],
        )

    def test_other_account_cannot_read_or_delete_conversation(self):
        conversation = self.store.create_conversation_id()
        self.assertTrue(self.store.append_message(conversation, "user", "Only for A"))
        self.user_id = "account-B"
        self.key = Fernet.generate_key()
        self.assertEqual(self.store.load_messages(conversation), [])
        self.assertFalse(self.store.delete_conversation(conversation))

        self.user_id = "account-A"
        self.key = Fernet.generate_key()
        self.assertEqual(self.store.load_messages(conversation), [])

    def test_locked_or_unauthenticated_session_cannot_read_or_write(self):
        conversation = self.store.create_conversation_id()
        self.assertIsNotNone(conversation)
        self.unlocked = False
        self.assertFalse(self.store.append_message(conversation, "user", "locked"))
        self.assertEqual(self.store.load_messages(conversation), [])
        self.unlocked = True
        self.authenticated = False
        self.assertFalse(self.store.append_message(conversation, "user", "logged out"))
        self.assertEqual(self.store.load_messages(conversation), [])

    def test_assistant_cannot_start_a_conversation_without_user_message(self):
        conversation = self.store.create_conversation_id()
        self.assertFalse(
            self.store.append_message(conversation, "assistant", "Unsolicited response")
        )
        self.assertEqual(self.store.load_messages(conversation), [])

    def test_concurrent_user_appends_are_serialized(self):
        conversation = self.store.create_conversation_id()
        barrier = Barrier(2)

        def append_question(question):
            barrier.wait(timeout=5)
            return self.store.append_message(conversation, "user", question)

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(
                append_question,
                ("Concurrent question A", "Concurrent question B"),
            ))

        self.assertEqual(sum(results), 1)
        messages = self.store.load_messages(conversation)
        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0]["role"], "user")
        self.assertIn(
            messages[0]["content"],
            ("Concurrent question A", "Concurrent question B"),
        )

    def test_messages_must_follow_alternating_user_assistant_turns(self):
        conversation = self.store.create_conversation_id()
        self.assertTrue(self.store.append_message(conversation, "user", "First question"))
        self.assertFalse(self.store.append_message(conversation, "user", "Duplicate user turn"))
        self.assertTrue(self.store.append_message(conversation, "assistant", "First answer"))
        self.assertFalse(self.store.append_message(conversation, "assistant", "Duplicate assistant turn"))
        self.assertTrue(self.store.append_message(conversation, "user", "Follow-up question"))
        self.assertTrue(self.store.append_message(conversation, "assistant", "Follow-up answer"))

        messages = self.store.load_messages(conversation)
        self.assertEqual(
            [message["role"] for message in messages],
            ["user", "assistant", "user", "assistant"],
        )
        self.assertEqual(
            [message["content"] for message in messages],
            ["First question", "First answer", "Follow-up question", "Follow-up answer"],
        )

    def test_invalid_roles_and_oversized_content_are_rejected(self):
        conversation = self.store.create_conversation_id()
        self.assertFalse(self.store.append_message(conversation, "system", "hidden prompt"))
        self.assertFalse(
            self.store.append_message(
                conversation, "user", "x" * (self.store.MAX_MESSAGE_CHARS + 1)
            )
        )

    def test_schema_initialization_failure_rolls_back_partial_tables(self):
        isolated_path = os.path.join(self.temp.name, "schema_rollback.sqlite3")
        setup = sqlite3.connect(isolated_path)
        setup.execute("CREATE TABLE users (id TEXT PRIMARY KEY)")
        setup.commit()
        setup.close()

        def deny_second_table(action, table_name, _database_name, _trigger_name):
            if action == sqlite3.SQLITE_CREATE_TABLE and table_name == "private_ask_ayna_messages":
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK

        def restricted_connection():
            connection = sqlite3.connect(isolated_path)
            connection.execute("PRAGMA foreign_keys = ON")
            connection.set_authorizer(deny_second_table)
            return connection

        restricted_store = SqlitePrivateAskAynaStore(
            connection_factory=restricted_connection,
            authenticated_user_id=lambda: "account-A",
            private_key_provider=lambda: self.key,
            encrypt=lambda value, key: Fernet(key).encrypt(value.encode()).decode(),
            decrypt=lambda value, key: Fernet(key).decrypt(value.encode()).decode(),
        )

        with self.assertRaises(sqlite3.DatabaseError):
            restricted_store.initialize_schema()

        connection = sqlite3.connect(isolated_path)
        try:
            tables = {
                row[0] for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }
            indexes = {
                row[0] for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='index'"
                )
            }
        finally:
            connection.close()

        self.assertEqual(tables, {"users"})
        self.assertFalse(any(name.startswith("idx_private_ask_ayna_") for name in indexes))

    def test_conversation_delete_rolls_back_messages_if_header_delete_fails(self):
        conversation = self.store.create_conversation_id()
        self.assertTrue(
            self.store.append_message(conversation, "user", "Keep this until deletion fully succeeds")
        )

        def deny_header_delete(action, table_name, _database_name, _trigger_name):
            if action == sqlite3.SQLITE_DELETE and table_name == "private_ask_ayna_conversations":
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK

        def restricted_connection():
            connection = self.connect()
            connection.set_authorizer(deny_header_delete)
            return connection

        restricted_store = SqlitePrivateAskAynaStore(
            connection_factory=restricted_connection,
            authenticated_user_id=lambda: self.user_id,
            private_key_provider=lambda: self.key,
            encrypt=lambda value, key: Fernet(key).encrypt(value.encode()).decode(),
            decrypt=lambda value, key: Fernet(key).decrypt(value.encode()).decode(),
        )

        self.assertFalse(restricted_store.delete_conversation(conversation))
        self.assertEqual(
            self.store.load_messages(conversation)[0]["content"],
            "Keep this until deletion fully succeeds",
        )
        self.assertEqual(
            self.store.list_conversations()[0]["id"],
            conversation,
        )

    def test_encryption_failure_does_not_persist_private_message(self):
        conversation = self.store.create_conversation_id()

        def fail_encryption(_value, _key):
            raise ValueError("synthetic encryption failure")

        failing_store = SqlitePrivateAskAynaStore(
            connection_factory=self.connect,
            authenticated_user_id=lambda: self.user_id,
            private_key_provider=lambda: self.key,
            encrypt=fail_encryption,
            decrypt=lambda value, key: Fernet(key).decrypt(value.encode()).decode(),
        )

        self.assertFalse(
            failing_store.append_message(conversation, "user", "Do not persist in plaintext")
        )
        connection = self.connect()
        try:
            count = connection.execute(
                """
                SELECT COUNT(*) FROM private_ask_ayna_messages
                WHERE user_id = ? AND conversation_id = ?
                """,
                (self.user_id, conversation),
            ).fetchone()[0]
            header_count = connection.execute(
                """
                SELECT COUNT(*) FROM private_ask_ayna_conversations
                WHERE user_id = ? AND id = ?
                """,
                (self.user_id, conversation),
            ).fetchone()[0]
        finally:
            connection.close()

        self.assertEqual(count, 0)
        self.assertEqual(header_count, 1)
        self.assertEqual(self.store.load_messages(conversation), [])

    def test_conversation_delete_is_account_scoped(self):
        conversation = self.store.create_conversation_id()
        self.assertTrue(self.store.append_message(conversation, "user", "delete me"))
        self.assertTrue(self.store.delete_conversation(conversation))
        self.assertEqual(self.store.load_messages(conversation), [])
        self.assertFalse(self.store.delete_conversation(conversation))


if __name__ == "__main__":
    unittest.main()
