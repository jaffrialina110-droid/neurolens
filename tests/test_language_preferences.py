"""Tests for per-account language preference storage."""
import sqlite3
import tempfile
import unittest
from pathlib import Path

from modules.language_preferences import (
    DEFAULT_LANGUAGE,
    SUPPORTED_LANGUAGES,
    get_language_preference,
    normalize_language,
    save_language_preference,
)


class LanguagePreferenceTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "language.sqlite3"
        with sqlite3.connect(self.db_path) as connection:
            connection.execute(
                "CREATE TABLE users (id TEXT PRIMARY KEY)"
            )
            connection.execute(
                """CREATE TABLE user_settings (
                    user_id TEXT PRIMARY KEY,
                    language TEXT DEFAULT 'English',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(user_id) REFERENCES users(id)
                )"""
            )
            connection.execute("INSERT INTO users (id) VALUES ('user-a')")
            connection.execute("INSERT INTO users (id) VALUES ('user-b')")

    def tearDown(self):
        self.temp_dir.cleanup()

    def connect(self):
        connection = sqlite3.connect(self.db_path)
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def test_only_two_exact_language_choices_are_supported(self):
        self.assertEqual(SUPPORTED_LANGUAGES, ("Roman English", "English"))
        for language in SUPPORTED_LANGUAGES:
            self.assertEqual(normalize_language(language), language)
        for invalid in ("Urdu", "roman english", "", None, 1):
            with self.subTest(language=invalid):
                self.assertEqual(normalize_language(invalid), DEFAULT_LANGUAGE)

    def test_missing_or_invalid_preference_defaults_to_english(self):
        self.assertEqual(
            get_language_preference("user-a", self.connect), DEFAULT_LANGUAGE
        )
        self.assertEqual(
            get_language_preference("../user-a", self.connect), DEFAULT_LANGUAGE
        )
        self.assertEqual(get_language_preference(None, self.connect), DEFAULT_LANGUAGE)

    def test_language_is_saved_and_loaded_per_account(self):
        self.assertTrue(
            save_language_preference("user-a", "Roman English", self.connect)
        )
        self.assertTrue(
            save_language_preference("user-b", "English", self.connect)
        )
        self.assertEqual(
            get_language_preference("user-a", self.connect), "Roman English"
        )
        self.assertEqual(
            get_language_preference("user-b", self.connect), "English"
        )

    def test_existing_preference_is_updated_not_duplicated(self):
        self.assertTrue(
            save_language_preference("user-a", "Roman English", self.connect)
        )
        self.assertTrue(
            save_language_preference("user-a", "English", self.connect)
        )
        self.assertEqual(get_language_preference("user-a", self.connect), "English")
        with self.connect() as connection:
            count = connection.execute(
                "SELECT COUNT(*) FROM user_settings WHERE user_id = 'user-a'"
            ).fetchone()[0]
        self.assertEqual(count, 1)

    def test_invalid_language_and_unknown_account_are_rejected(self):
        self.assertFalse(
            save_language_preference("user-a", "Urdu", self.connect)
        )
        self.assertFalse(
            save_language_preference("missing-user", "English", self.connect)
        )
        self.assertFalse(
            save_language_preference("user-a", "English", None)
        )

    def test_database_errors_fail_safely(self):
        def broken_connection():
            raise sqlite3.OperationalError("database unavailable")

        self.assertEqual(
            get_language_preference("user-a", broken_connection), DEFAULT_LANGUAGE
        )
        self.assertFalse(
            save_language_preference("user-a", "Roman English", broken_connection)
        )


if __name__ == "__main__":
    unittest.main()
