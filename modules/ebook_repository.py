"""Account-scoped SQLite repository for private eBook chapters.

All encryption and decryption functions are injected by the caller. The caller
must authenticate the account and verify its unlocked vault before calling.
"""
import secrets
import sqlite3
from datetime import datetime

from modules.ebook_metadata import (
    EbookMetadataError,
    decrypt_ebook_metadata,
    encrypt_ebook_metadata,
)
from modules.ebook_metadata_migration import (
    EbookMetadataMigrationError,
    migrate_user_ebook_metadata,
)


class EbookRepositoryError(RuntimeError):
    """Raised when a private eBook database operation cannot complete."""


def initialize_ebook_schema(connection):
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS ebook_chapters (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            chapter_title TEXT NOT NULL,
            category TEXT DEFAULT 'Personal Writing',
            encrypted_title TEXT,
            encrypted_category TEXT,
            encrypted_content TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
        """
    )
    connection.commit()


def _migrate(connection, user_id, encrypt_text):
    return migrate_user_ebook_metadata(connection, user_id, encrypt_text)


def save_chapter(
    connection, user_id, title, category, content, encrypt_text,
    chapter_id=None, timestamp=None,
):
    if not isinstance(connection, sqlite3.Connection):
        raise EbookRepositoryError("A SQLite connection is required.")
    if type(user_id) is not str or not user_id:
        raise EbookRepositoryError("A valid account is required.")
    title = title.strip() if type(title) is str else ""
    content = content.strip() if type(content) is str else ""
    category = category.strip() if type(category) is str and category.strip() else "Personal Writing"
    if not title or not content:
        raise EbookRepositoryError("Title and content are required.")
    try:
        metadata = encrypt_ebook_metadata(title, category, encrypt_text)
        encrypted_content = encrypt_text(content)
        if type(encrypted_content) is not str or not encrypted_content:
            raise EbookMetadataError("Invalid encrypted chapter content.")
        chapter_id = chapter_id or secrets.token_hex(16)
        timestamp = timestamp or datetime.now().isoformat()
        connection.execute("BEGIN IMMEDIATE")
        _migrate(connection, user_id, encrypt_text)
        connection.execute(
            """
            INSERT INTO ebook_chapters (
                id, user_id, chapter_title, category, encrypted_title,
                encrypted_category, encrypted_content, created_at, updated_at
            ) VALUES (?, ?, '', '', ?, ?, ?, ?, ?)
            """,
            (
                chapter_id, user_id, metadata["encrypted_title"],
                metadata["encrypted_category"], encrypted_content,
                timestamp, timestamp,
            ),
        )
        connection.commit()
        return chapter_id
    except Exception as exc:
        connection.rollback()
        if isinstance(exc, EbookRepositoryError):
            raise
        raise EbookRepositoryError("Chapter could not be saved.") from exc


def load_chapters(connection, user_id, encrypt_text, decrypt_text):
    if not isinstance(connection, sqlite3.Connection):
        raise EbookRepositoryError("A SQLite connection is required.")
    if type(user_id) is not str or not user_id:
        raise EbookRepositoryError("A valid account is required.")
    try:
        connection.execute("BEGIN IMMEDIATE")
        _migrate(connection, user_id, encrypt_text)
        connection.commit()
    except (sqlite3.Error, EbookMetadataMigrationError, ValueError, TypeError) as exc:
        connection.rollback()
        # Do not continue into legacy plaintext metadata fallback when the
        # account-scoped encryption migration has failed.
        raise EbookRepositoryError("Chapter metadata migration failed.") from exc

    try:
        connection.execute("BEGIN IMMEDIATE")
        rows = connection.execute(
            """
            SELECT * FROM ebook_chapters
            WHERE user_id = ? ORDER BY created_at DESC
            """,
            (user_id,),
        ).fetchall()

        output = []
        for raw in rows:
            chapter = dict(raw) if isinstance(raw, sqlite3.Row) else dict(zip(
                [item[0] for item in connection.execute(
                    "SELECT * FROM ebook_chapters LIMIT 0"
                ).description], raw
            ))
            try:
                encrypted_title = chapter.get("encrypted_title")
                encrypted_category = chapter.get("encrypted_category")
                if encrypted_title or encrypted_category:
                    metadata = decrypt_ebook_metadata(chapter, decrypt_text)
                    title, category = metadata["title"], metadata["category"]

                    # The migration layer cannot verify ciphertext because it
                    # does not own the unlocked account key. Once this
                    # repository successfully decrypts both fields, it is safe
                    # to remove any leftover legacy plaintext copies.
                    if chapter.get("chapter_title") or chapter.get("category"):
                        try:
                            connection.execute(
                                """
                                UPDATE ebook_chapters
                                SET chapter_title = '', category = ''
                                WHERE id = ? AND user_id = ?
                                """,
                                (chapter["id"], user_id),
                            )
                        except sqlite3.Error:
                            raise
                else:
                    title = chapter.get("chapter_title")
                    category = chapter.get("category") or "Personal Writing"
                    if type(title) is not str or not title.strip():
                        continue
                content = decrypt_text(chapter["encrypted_content"])
                output.append({
                    "id": chapter["id"], "title": title, "category": category,
                    "content": content, "created_at": chapter["created_at"],
                })
            except sqlite3.Error:
                raise
            except Exception:
                # Preserve unreadable records rather than clearing their
                # legacy plaintext; surface them in a future integrity view.
                continue
        connection.commit()
        return output
    except sqlite3.Error as exc:
        connection.rollback()
        raise EbookRepositoryError("Chapters could not be loaded safely.") from exc


def delete_chapter(connection, user_id, chapter_id):
    if type(user_id) is not str or not user_id or type(chapter_id) is not str:
        return False
    try:
        cursor = connection.execute(
            "DELETE FROM ebook_chapters WHERE id = ? AND user_id = ?",
            (chapter_id, user_id),
        )
        connection.commit()
        return cursor.rowcount == 1
    except sqlite3.Error as exc:
        connection.rollback()
        raise EbookRepositoryError("Chapter could not be deleted.") from exc
