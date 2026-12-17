"""Encrypted, account-scoped persistence for Private Ask Ayna conversations.

This is an isolated storage adapter, not a UI or authentication system.
Callers must inject trusted server-side identity, vault-key, encryption, and
connection providers. Schema creation is explicit and must target an approved
non-production database until separately reviewed.
"""

import secrets
import sqlite3
from datetime import datetime


class PrivateAskAynaStoreError(RuntimeError):
    """Raised when private conversation storage cannot fail closed."""


class SqlitePrivateAskAynaStore:
    MAX_MESSAGE_CHARS = 20000
    ALLOWED_ROLES = frozenset({"user", "assistant"})

    def __init__(
        self,
        *,
        connection_factory,
        authenticated_user_id,
        private_key_provider,
        encrypt,
        decrypt,
    ):
        if not callable(connection_factory):
            raise PrivateAskAynaStoreError("Trusted connection factory required.")
        if not callable(authenticated_user_id):
            raise PrivateAskAynaStoreError("Authenticated identity provider required.")
        if not callable(private_key_provider):
            raise PrivateAskAynaStoreError("Private vault key provider required.")
        if not callable(encrypt) or not callable(decrypt):
            raise PrivateAskAynaStoreError("Encryption and decryption providers required.")
        self._connection_factory = connection_factory
        self._authenticated_user_id = authenticated_user_id
        self._private_key_provider = private_key_provider
        self._encrypt = encrypt
        self._decrypt = decrypt

    def initialize_schema(self):
        """Explicitly create the isolated table; never called by construction."""
        connection = self._connect()
        try:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS private_ask_ayna_conversations (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    title TEXT NOT NULL DEFAULT 'Private conversation',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(user_id) REFERENCES users(id)
                )
                """
            )
            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_private_ask_ayna_conversation_owner
                ON private_ask_ayna_conversations(user_id, updated_at)
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS private_ask_ayna_messages (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    conversation_id TEXT NOT NULL,
                    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
                    encrypted_content TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(user_id) REFERENCES users(id)
                )
                """
            )
            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_private_ask_ayna_owner_conversation
                ON private_ask_ayna_messages(user_id, conversation_id, created_at)
                """
            )
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def create_conversation_id(self):
        """Return an opaque conversation ID only for an authenticated unlocked user."""
        identity = self._identity_and_key()
        if identity is None:
            return None
        user_id, _key = identity
        conversation_id = secrets.token_hex(16)
        now = datetime.now().isoformat()
        connection = self._connect()
        try:
            connection.execute(
                """
                INSERT INTO private_ask_ayna_conversations
                    (id, user_id, title, created_at, updated_at)
                VALUES (?, ?, 'Private conversation', ?, ?)
                """,
                (conversation_id, user_id, now, now),
            )
            connection.commit()
            return conversation_id
        except Exception:
            connection.rollback()
            return None
        finally:
            connection.close()

    def list_conversations(self, limit=50):
        identity = self._identity_and_key()
        if identity is None or type(limit) is not int or not 1 <= limit <= 100:
            return []
        user_id, _key = identity
        connection = self._connect()
        try:
            rows = connection.execute(
                """
                SELECT id, title, created_at, updated_at
                FROM private_ask_ayna_conversations
                WHERE user_id = ?
                ORDER BY updated_at DESC, id DESC
                LIMIT ?
                """,
                (user_id, limit),
            ).fetchall()
            return [
                {"id": row[0], "title": row[1], "created_at": row[2], "updated_at": row[3]}
                for row in rows
            ]
        except Exception:
            return []
        finally:
            connection.close()

    def append_message(self, conversation_id, role, content):
        identity = self._identity_and_key()
        if identity is None:
            return False
        user_id, key = identity
        if (
            type(conversation_id) is not str
            or len(conversation_id) != 32
            or any(c not in "0123456789abcdef" for c in conversation_id)
            or type(role) is not str
            or role not in self.ALLOWED_ROLES
            or type(content) is not str
            or not content.strip()
            or len(content) > self.MAX_MESSAGE_CHARS
        ):
            return False
        connection = self._connect()
        try:
            # Acquire SQLite's write reservation before reading the last role.
            # This serializes competing appends so two requests cannot both
            # validate against the same previous message and create duplicate turns.
            connection.execute("BEGIN IMMEDIATE")
            # Require an existing conversation owned by this account.
            exists = connection.execute(
                """
                SELECT 1 FROM private_ask_ayna_conversations
                WHERE user_id = ? AND id = ?
                LIMIT 1
                """,
                (user_id, conversation_id),
            ).fetchone()
            if exists is None:
                connection.rollback()
                return False
            last_message = connection.execute(
                """
                SELECT role FROM private_ask_ayna_messages
                WHERE user_id = ? AND conversation_id = ?
                ORDER BY created_at DESC, id DESC
                LIMIT 1
                """,
                (user_id, conversation_id),
            ).fetchone()
            # Enforce user -> assistant -> user turn order. This prevents
            # unsolicited assistant replies and duplicate consecutive turns.
            if role == "assistant" and (
                last_message is None or last_message[0] != "user"
            ):
                connection.rollback()
                return False
            if role == "user" and last_message is not None and last_message[0] == "user":
                connection.rollback()
                return False
            encrypted = self._encrypt(content, key)
            if type(encrypted) is not str or not encrypted:
                return False
            connection.execute(
                """
                INSERT INTO private_ask_ayna_messages
                    (id, user_id, conversation_id, role, encrypted_content, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    secrets.token_hex(16), user_id, conversation_id, role,
                    encrypted, datetime.now().isoformat(),
                ),
            )
            connection.execute(
                """
                UPDATE private_ask_ayna_conversations
                SET updated_at = ?
                WHERE user_id = ? AND id = ?
                """,
                (datetime.now().isoformat(), user_id, conversation_id),
            )
            connection.commit()
            return True
        except Exception:
            connection.rollback()
            return False
        finally:
            connection.close()

    def load_messages(self, conversation_id):
        identity = self._identity_and_key()
        if identity is None:
            return []
        user_id, key = identity
        if (
            type(conversation_id) is not str
            or len(conversation_id) != 32
            or any(c not in "0123456789abcdef" for c in conversation_id)
        ):
            return []
        connection = self._connect()
        try:
            rows = connection.execute(
                """
                SELECT role, encrypted_content, created_at
                FROM private_ask_ayna_messages
                WHERE user_id = ? AND conversation_id = ?
                ORDER BY created_at ASC, id ASC
                """,
                (user_id, conversation_id),
            ).fetchall()
            messages = []
            for role, encrypted, created_at in rows:
                if role not in self.ALLOWED_ROLES or type(encrypted) is not str:
                    continue
                try:
                    content = self._decrypt(encrypted, key)
                except Exception:
                    continue
                if type(content) is str:
                    messages.append({
                        "role": role, "content": content, "created_at": created_at,
                    })
            return messages
        except Exception:
            return []
        finally:
            connection.close()

    def delete_conversation(self, conversation_id):
        identity = self._identity_and_key()
        if identity is None:
            return False
        user_id, _key = identity
        if (
            type(conversation_id) is not str
            or len(conversation_id) != 32
            or any(c not in "0123456789abcdef" for c in conversation_id)
        ):
            return False
        connection = self._connect()
        try:
            connection.execute(
                """
                DELETE FROM private_ask_ayna_messages
                WHERE user_id = ? AND conversation_id = ?
                """,
                (user_id, conversation_id),
            )
            cursor = connection.execute(
                """
                DELETE FROM private_ask_ayna_conversations
                WHERE user_id = ? AND id = ?
                """,
                (user_id, conversation_id),
            )
            connection.commit()
            return cursor.rowcount > 0
        except Exception:
            connection.rollback()
            return False
        finally:
            connection.close()

    def _identity_and_key(self):
        try:
            user_id = self._authenticated_user_id()
            key = self._private_key_provider()
        except Exception:
            return None
        if (
            type(user_id) is not str or not user_id.strip()
            or type(key) is not bytes or not key
        ):
            return None
        return user_id, key

    def _connect(self):
        connection = self._connection_factory()
        if not isinstance(connection, sqlite3.Connection):
            raise PrivateAskAynaStoreError("A trusted SQLite connection is required.")
        return connection
