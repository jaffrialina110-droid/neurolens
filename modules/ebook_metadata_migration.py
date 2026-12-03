"""Transactional, per-account migration for private eBook metadata.

This module is deliberately independent of Streamlit and the application's
live database connection. The caller must provide an already-authenticated
account ID and that account's unlocked-key encryption function.
"""

from collections.abc import Callable
import sqlite3


class EbookMetadataMigrationError(ValueError):
    """Raised when legacy metadata cannot be safely migrated."""


def migrate_user_ebook_metadata(
    connection: sqlite3.Connection,
    user_id: str,
    encrypt_text: Callable[[str], str],
) -> int:
    """Encrypt one user's legacy title/category fields in one transaction.

    Adds nullable ciphertext columns when absent. Each migrated row receives
    ciphertext before the legacy plaintext columns are cleared. A savepoint
    ensures schema/data changes roll back together if any row fails.
    Returns the number of rows newly migrated. Repeated calls are idempotent.
    """
    if not isinstance(connection, sqlite3.Connection):
        raise EbookMetadataMigrationError("A SQLite connection is required.")
    if type(user_id) is not str or not user_id.strip():
        raise EbookMetadataMigrationError("A valid account ID is required.")
    if not callable(encrypt_text):
        raise EbookMetadataMigrationError("A valid encryption function is required.")

    savepoint = "ebook_metadata_migration"
    try:
        connection.execute(f"SAVEPOINT {savepoint}")

        table = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
            ("ebook_chapters",),
        ).fetchone()
        if table is None:
            raise EbookMetadataMigrationError("The eBook table does not exist.")

        columns = {
            row[1]
            for row in connection.execute("PRAGMA table_info(ebook_chapters)")
        }
        required = {"id", "user_id", "chapter_title", "category"}
        if not required.issubset(columns):
            raise EbookMetadataMigrationError("The legacy eBook schema is incomplete.")

        if "encrypted_title" not in columns:
            connection.execute(
                "ALTER TABLE ebook_chapters ADD COLUMN encrypted_title TEXT"
            )
        if "encrypted_category" not in columns:
            connection.execute(
                "ALTER TABLE ebook_chapters ADD COLUMN encrypted_category TEXT"
            )

        rows = connection.execute(
            """
            SELECT id, chapter_title, category, encrypted_title, encrypted_category
            FROM ebook_chapters
            WHERE user_id = ?
            """,
            (user_id,),
        ).fetchall()

        migrated = 0
        for row_id, title, category, encrypted_title, encrypted_category in rows:
            has_title_cipher = isinstance(encrypted_title, str) and bool(encrypted_title)
            has_category_cipher = (
                isinstance(encrypted_category, str) and bool(encrypted_category)
            )

            if has_title_cipher != has_category_cipher:
                raise EbookMetadataMigrationError(
                    "A row has incomplete encrypted metadata; refusing to overwrite it."
                )

            if has_title_cipher and has_category_cipher:
                # A previous completed migration may be encountered again.
                if title or category:
                    connection.execute(
                        """
                        UPDATE ebook_chapters
                        SET chapter_title = '', category = ''
                        WHERE id = ? AND user_id = ?
                        """,
                        (row_id, user_id),
                    )
                continue

            if type(title) is not str or not title.strip():
                raise EbookMetadataMigrationError(
                    "A legacy chapter title is empty; migration cannot continue."
                )
            normalized_category = (
                category if isinstance(category, str) and category.strip()
                else "Personal Writing"
            )

            encrypted_title = encrypt_text(title)
            encrypted_category = encrypt_text(normalized_category)
            if (
                type(encrypted_title) is not str or not encrypted_title
                or type(encrypted_category) is not str or not encrypted_category
            ):
                raise EbookMetadataMigrationError(
                    "The encryption function did not return valid ciphertext."
                )

            connection.execute(
                """
                UPDATE ebook_chapters
                SET encrypted_title = ?,
                    encrypted_category = ?,
                    chapter_title = '',
                    category = ''
                WHERE id = ? AND user_id = ?
                """,
                (encrypted_title, encrypted_category, row_id, user_id),
            )
            migrated += 1

        connection.execute(f"RELEASE SAVEPOINT {savepoint}")
        return migrated

    except Exception as exc:
        try:
            connection.execute(f"ROLLBACK TO SAVEPOINT {savepoint}")
            connection.execute(f"RELEASE SAVEPOINT {savepoint}")
        except sqlite3.Error:
            pass
        if isinstance(exc, EbookMetadataMigrationError):
            raise
        raise EbookMetadataMigrationError(
            "eBook metadata migration failed; changes were rolled back."
        ) from exc
