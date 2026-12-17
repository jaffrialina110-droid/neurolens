import sqlite3
import unittest

from modules.ebook_metadata_migration import (
    EbookMetadataMigrationError,
    migrate_user_ebook_metadata,
)


class EbookMetadataMigrationTests(unittest.TestCase):
    @staticmethod
    def encrypt(value):
        return "cipher:" + value[::-1]

    @staticmethod
    def decrypt(value):
        if not value.startswith("cipher:"):
            raise ValueError("invalid ciphertext")
        return value[len("cipher:"):][::-1]

    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.execute("""
            CREATE TABLE ebook_chapters (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                chapter_title TEXT NOT NULL,
                category TEXT DEFAULT 'Personal Writing',
                encrypted_content TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        self.connection.executemany(
            """
            INSERT INTO ebook_chapters
                (id, user_id, chapter_title, category, encrypted_content,
                 created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [
                ("a1", "alice", "Alice private title", "Research Notes",
                 "content-cipher", "2026-01-01", "2026-01-01"),
                ("b1", "bob", "Bob private title", "Personal Writing",
                 "content-cipher", "2026-01-01", "2026-01-01"),
            ],
        )
        self.connection.commit()

    def tearDown(self):
        self.connection.close()

    def test_migrates_only_selected_user_and_clears_plaintext(self):
        count = migrate_user_ebook_metadata(
            self.connection, "alice", self.encrypt
        )
        self.assertEqual(count, 1)
        alice = self.connection.execute(
            """
            SELECT chapter_title, category, encrypted_title, encrypted_category
            FROM ebook_chapters WHERE id = 'a1'
            """
        ).fetchone()
        self.assertEqual(alice[:2], ("", ""))
        self.assertEqual(self.decrypt(alice[2]), "Alice private title")
        self.assertEqual(self.decrypt(alice[3]), "Research Notes")

        bob = self.connection.execute(
            "SELECT chapter_title, category FROM ebook_chapters WHERE id = 'b1'"
        ).fetchone()
        self.assertEqual(bob, ("Bob private title", "Personal Writing"))

    def test_encrypted_only_new_row_fits_legacy_not_null_schema(self):
        migrate_user_ebook_metadata(
            self.connection, "alice", self.encrypt
        )
        self.connection.execute(
            """
            INSERT INTO ebook_chapters (
                id, user_id, chapter_title, category,
                encrypted_title, encrypted_category, encrypted_content,
                created_at, updated_at
            )
            VALUES (?, ?, '', '', ?, ?, ?, ?, ?)
            """,
            (
                "a2", "alice",
                self.encrypt("New private title"),
                self.encrypt("Private Category"),
                "content-cipher", "2026-01-02", "2026-01-02",
            ),
        )
        row = self.connection.execute(
            """
            SELECT chapter_title, category, encrypted_title, encrypted_category
            FROM ebook_chapters WHERE id = 'a2'
            """
        ).fetchone()
        self.assertEqual(row[:2], ("", ""))
        self.assertEqual(self.decrypt(row[2]), "New private title")
        self.assertEqual(self.decrypt(row[3]), "Private Category")

    def test_migration_is_idempotent(self):
        self.assertEqual(
            migrate_user_ebook_metadata(self.connection, "alice", self.encrypt), 1
        )
        self.assertEqual(
            migrate_user_ebook_metadata(self.connection, "alice", self.encrypt), 0
        )

    def test_encryption_failure_rolls_back_schema_and_data(self):
        def fail(_value):
            raise RuntimeError("simulated failure")

        with self.assertRaises(EbookMetadataMigrationError):
            migrate_user_ebook_metadata(self.connection, "alice", fail)

        columns = {
            row[1]
            for row in self.connection.execute("PRAGMA table_info(ebook_chapters)")
        }
        self.assertNotIn("encrypted_title", columns)
        row = self.connection.execute(
            "SELECT chapter_title, category FROM ebook_chapters WHERE id = 'a1'"
        ).fetchone()
        self.assertEqual(row, ("Alice private title", "Research Notes"))

    def test_partial_ciphertext_fails_without_overwriting(self):
        self.connection.execute(
            "ALTER TABLE ebook_chapters ADD COLUMN encrypted_title TEXT"
        )
        self.connection.execute(
            "ALTER TABLE ebook_chapters ADD COLUMN encrypted_category TEXT"
        )
        self.connection.execute(
            "UPDATE ebook_chapters SET encrypted_title = 'cipher:existing' WHERE id = 'a1'"
        )
        self.connection.commit()

        with self.assertRaises(EbookMetadataMigrationError):
            migrate_user_ebook_metadata(self.connection, "alice", self.encrypt)

        title, category = self.connection.execute(
            "SELECT chapter_title, category FROM ebook_chapters WHERE id = 'a1'"
        ).fetchone()
        self.assertEqual((title, category), ("Alice private title", "Research Notes"))

    def test_existing_ciphertext_never_erases_remaining_plaintext_without_verification(self):
        self.connection.execute(
            "ALTER TABLE ebook_chapters ADD COLUMN encrypted_title TEXT"
        )
        self.connection.execute(
            "ALTER TABLE ebook_chapters ADD COLUMN encrypted_category TEXT"
        )
        self.connection.execute(
            """
            UPDATE ebook_chapters
            SET encrypted_title = ?, encrypted_category = ?
            WHERE id = 'a1'
            """,
            ("cipher:possibly-corrupt", "cipher:possibly-corrupt"),
        )
        self.connection.commit()

        self.assertEqual(
            migrate_user_ebook_metadata(self.connection, "alice", self.encrypt), 0
        )
        row = self.connection.execute(
            "SELECT chapter_title, category FROM ebook_chapters WHERE id = 'a1'"
        ).fetchone()
        self.assertEqual(row, ("Alice private title", "Research Notes"))

    def test_empty_legacy_title_fails_closed(self):
        self.connection.execute(
            "UPDATE ebook_chapters SET chapter_title = '' WHERE id = 'a1'"
        )
        self.connection.commit()
        with self.assertRaises(EbookMetadataMigrationError):
            migrate_user_ebook_metadata(self.connection, "alice", self.encrypt)

    def test_requires_account_id_and_encryptor(self):
        for user_id, encryptor in (("", self.encrypt), ("alice", None)):
            with self.subTest(user_id=user_id, encryptor=encryptor):
                with self.assertRaises(EbookMetadataMigrationError):
                    migrate_user_ebook_metadata(
                        self.connection, user_id, encryptor
                    )


if __name__ == "__main__":
    unittest.main()
