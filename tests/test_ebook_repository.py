import sqlite3
import unittest

from modules.ebook_repository import (
    EbookRepositoryError,
    delete_chapter,
    initialize_ebook_schema,
    load_chapters,
    save_chapter,
)


def encrypt(value):
    return "enc::" + value[::-1]


def decrypt(value):
    if type(value) is not str or not value.startswith("enc::"):
        raise ValueError("wrong key or corrupt ciphertext")
    return value[5:][::-1]


class EbookRepositoryIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.db.execute("CREATE TABLE users (id TEXT PRIMARY KEY)")
        self.db.executemany("INSERT INTO users(id) VALUES (?)", [("alice",), ("bob",)])
        # Deliberately begin with the legacy schema and its NOT NULL title.
        self.db.execute("""
            CREATE TABLE ebook_chapters (
                id TEXT PRIMARY KEY, user_id TEXT NOT NULL,
                chapter_title TEXT NOT NULL,
                category TEXT DEFAULT 'Personal Writing',
                encrypted_content TEXT NOT NULL,
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL
            )
        """)
        self.db.execute("""
            INSERT INTO ebook_chapters VALUES
            ('legacy-a', 'alice', 'Alice legacy title', 'Research Notes',
             ?, '2026-01-01', '2026-01-01')
        """, (encrypt("Alice legacy body"),))
        self.db.execute("""
            INSERT INTO ebook_chapters VALUES
            ('legacy-b', 'bob', 'Bob legacy title', 'Personal Writing',
             ?, '2026-01-01', '2026-01-01')
        """, (encrypt("Bob legacy body"),))
        self.db.commit()

    def tearDown(self):
        self.db.close()

    def test_save_migrates_owner_and_stores_new_values_ciphertext_only(self):
        chapter_id = save_chapter(
            self.db, "alice", "New title", "Neuroscience", "New body",
            encrypt, chapter_id="new-a", timestamp="2026-01-02",
        )
        self.assertEqual(chapter_id, "new-a")
        row = self.db.execute(
            "SELECT * FROM ebook_chapters WHERE id = 'new-a'"
        ).fetchone()
        self.assertEqual(row["chapter_title"], "")
        self.assertEqual(row["category"], "")
        self.assertEqual(decrypt(row["encrypted_title"]), "New title")
        self.assertEqual(decrypt(row["encrypted_category"]), "Neuroscience")
        self.assertEqual(decrypt(row["encrypted_content"]), "New body")
        old = self.db.execute(
            "SELECT * FROM ebook_chapters WHERE id = 'legacy-a'"
        ).fetchone()
        self.assertEqual(old["chapter_title"], "")
        self.assertEqual(decrypt(old["encrypted_title"]), "Alice legacy title")
        # Bob is untouched until Bob's own vault is unlocked.
        bob = self.db.execute(
            "SELECT chapter_title, encrypted_title FROM ebook_chapters WHERE id = 'legacy-b'"
        ).fetchone()
        self.assertEqual(tuple(bob), ("Bob legacy title", None))

    def test_load_returns_decrypted_records_and_repeated_load_is_idempotent(self):
        first = load_chapters(self.db, "alice", encrypt, decrypt)
        second = load_chapters(self.db, "alice", encrypt, decrypt)
        self.assertEqual(first, second)
        self.assertEqual(first[0]["title"], "Alice legacy title")
        self.assertEqual(first[0]["content"], "Alice legacy body")
        self.assertEqual(
            self.db.execute("SELECT chapter_title FROM ebook_chapters WHERE id='legacy-a'").fetchone()[0],
            "",
        )

    def test_wrong_key_fails_closed_without_plaintext_fallback(self):
        save_chapter(self.db, "alice", "Secret title", "Secret category",
                     "Secret body", encrypt, chapter_id="enc-a")
        results = load_chapters(
            self.db, "alice", encrypt,
            lambda value: (_ for _ in ()).throw(ValueError("wrong key")),
        )
        self.assertEqual(results, [])

    def test_verified_ciphertext_clears_remaining_legacy_plaintext(self):
        self.db.execute("ALTER TABLE ebook_chapters ADD COLUMN encrypted_title TEXT")
        self.db.execute("ALTER TABLE ebook_chapters ADD COLUMN encrypted_category TEXT")
        self.db.execute(
            """
            UPDATE ebook_chapters
            SET encrypted_title = ?, encrypted_category = ?
            WHERE id = 'legacy-a'
            """,
            (encrypt("Alice legacy title"), encrypt("Research Notes")),
        )
        self.db.commit()

        chapters = load_chapters(self.db, "alice", encrypt, decrypt)
        self.assertEqual(chapters[0]["title"], "Alice legacy title")
        self.assertEqual(chapters[0]["category"], "Research Notes")
        stored = self.db.execute(
            "SELECT chapter_title, category FROM ebook_chapters WHERE id='legacy-a'"
        ).fetchone()
        self.assertEqual(tuple(stored), ("", ""))

    def test_corrupt_ciphertext_preserves_legacy_plaintext_for_recovery(self):
        self.db.execute("ALTER TABLE ebook_chapters ADD COLUMN encrypted_title TEXT")
        self.db.execute("ALTER TABLE ebook_chapters ADD COLUMN encrypted_category TEXT")
        self.db.execute(
            """
            UPDATE ebook_chapters
            SET encrypted_title = ?, encrypted_category = ?
            WHERE id = 'legacy-a'
            """,
            ("corrupt-title", "corrupt-category"),
        )
        self.db.commit()

        chapters = load_chapters(self.db, "alice", encrypt, decrypt)
        self.assertEqual(chapters, [])
        stored = self.db.execute(
            "SELECT chapter_title, category FROM ebook_chapters WHERE id='legacy-a'"
        ).fetchone()
        self.assertEqual(tuple(stored), ("Alice legacy title", "Research Notes"))

    def test_partial_or_corrupt_encrypted_metadata_never_falls_back_to_plaintext(self):
        # Add encrypted columns to the legacy table without migrating this
        # row; schema initialization alone is intentionally additive/create-only.
        self.db.execute("ALTER TABLE ebook_chapters ADD COLUMN encrypted_title TEXT")
        self.db.execute("ALTER TABLE ebook_chapters ADD COLUMN encrypted_category TEXT")
        self.db.execute(
            """
            UPDATE ebook_chapters
            SET encrypted_title = ?, encrypted_category = NULL,
                chapter_title = ?, category = ?
            WHERE id = ?
            """,
            ("corrupt-ciphertext", "PLAINTEXT MUST NOT LEAK",
             "Legacy category", "legacy-a"),
        )
        self.db.commit()
        with self.assertRaises(EbookRepositoryError):
            load_chapters(self.db, "alice", encrypt, decrypt)

    def test_migration_encryption_failure_does_not_return_legacy_plaintext(self):
        def fail_encrypt(_value):
            raise ValueError("simulated encryption failure")

        with self.assertRaises(EbookRepositoryError):
            load_chapters(self.db, "alice", fail_encrypt, decrypt)

        columns = {
            row[1] for row in self.db.execute("PRAGMA table_info(ebook_chapters)")
        }
        self.assertNotIn("encrypted_title", columns)
        row = self.db.execute(
            "SELECT chapter_title, category FROM ebook_chapters WHERE id='legacy-a'"
        ).fetchone()
        self.assertEqual(tuple(row), ("Alice legacy title", "Research Notes"))

    def test_account_scoping_and_delete(self):
        self.assertFalse(delete_chapter(self.db, "bob", "legacy-a"))
        self.assertTrue(delete_chapter(self.db, "alice", "legacy-a"))
        self.assertIsNone(self.db.execute(
            "SELECT id FROM ebook_chapters WHERE id='legacy-a'"
        ).fetchone())
        self.assertIsNotNone(self.db.execute(
            "SELECT id FROM ebook_chapters WHERE id='legacy-b'"
        ).fetchone())

    def test_delete_database_failure_rolls_back_and_preserves_chapter(self):
        self.db.execute("""
            CREATE TRIGGER reject_ebook_delete
            BEFORE DELETE ON ebook_chapters
            BEGIN
                SELECT RAISE(ABORT, 'simulated delete failure');
            END;
        """)
        self.db.commit()

        with self.assertRaises(EbookRepositoryError):
            delete_chapter(self.db, "alice", "legacy-a")

        stored = self.db.execute(
            "SELECT id, user_id, chapter_title FROM ebook_chapters WHERE id = ?",
            ("legacy-a",),
        ).fetchone()
        self.assertIsNotNone(stored)
        self.assertEqual(tuple(stored), ("legacy-a", "alice", "Alice legacy title"))

    def test_real_fernet_encryption_roundtrips_into_pdf_export(self):
        from cryptography.fernet import Fernet
        from modules.ebook_pdf import build_ebook_pdf

        key = Fernet.generate_key()
        cipher = Fernet(key)
        real_encrypt = lambda value: cipher.encrypt(value.encode("utf-8")).decode("utf-8")
        real_decrypt = lambda value: cipher.decrypt(value.encode("utf-8")).decode("utf-8")

        save_chapter(
            self.db, "alice", "Encrypted chapter", "Neuroscience",
            "This content is decrypted only for the unlocked owner.",
            real_encrypt, chapter_id="fernet-a", timestamp="2026-01-03",
        )
        chapters = load_chapters(
            self.db, "alice", real_encrypt, real_decrypt,
        )
        self.assertEqual(len(chapters), 1)
        self.assertEqual(chapters[0]["title"], "Encrypted chapter")
        self.assertEqual(
            chapters[0]["content"],
            "This content is decrypted only for the unlocked owner.",
        )

        pdf = build_ebook_pdf("Private eBook", chapters, "NeuroLens user")
        self.assertTrue(pdf.startswith(b"%PDF-"))
        self.assertGreater(len(pdf), 500)

    def test_new_schema_is_compatible_with_repository_schema_initializer(self):
        fresh = sqlite3.connect(":memory:")
        try:
            initialize_ebook_schema(fresh)
            columns = {row[1] for row in fresh.execute(
                "PRAGMA table_info(ebook_chapters)"
            )}
            self.assertTrue({"encrypted_title", "encrypted_category"} <= columns)
        finally:
            fresh.close()


if __name__ == "__main__":
    unittest.main()
