"""Tests for the isolated staging database configuration boundary."""

import unittest

from modules.staging_database_config import (
    StagingDatabaseConfigError,
    load_staging_database_config,
)


class StagingDatabaseConfigTests(unittest.TestCase):
    def test_requires_explicit_staging_environment(self):
        with self.assertRaises(StagingDatabaseConfigError):
            load_staging_database_config({
                "NEUROLENS_STAGING_DATABASE_URL": "postgresql://host/staging",
            })

    def test_requires_dedicated_staging_url(self):
        with self.assertRaises(StagingDatabaseConfigError):
            load_staging_database_config({
                "NEUROLENS_ENV": "staging",
                "NEUROLENS_DB": "local.sqlite3",
                "NEUROLENS_DB_PATH": "legacy.sqlite3",
                "SUPABASE_URL": "https://example.supabase.co",
                "SUPABASE_KEY": "must-not-be-used",
            })

    def test_accepts_only_explicit_postgresql_url(self):
        config = load_staging_database_config({
            "NEUROLENS_ENV": "staging",
            "NEUROLENS_STAGING_DATABASE_URL": "postgresql://user:secret@staging-db.example.net/neurolens_stage",
        })
        self.assertEqual(
            config.url,
            "postgresql://user:secret@staging-db.example.net/neurolens_stage",
        )

    def test_rejects_sqlite_and_other_schemes(self):
        for url in ("sqlite:///staging.db", "https://example.test/db"):
            with self.subTest(url=url):
                with self.assertRaises(StagingDatabaseConfigError):
                    load_staging_database_config({
                        "NEUROLENS_ENV": "staging",
                        "NEUROLENS_STAGING_DATABASE_URL": url,
                    })

    def test_rejects_obvious_production_identifiers(self):
        for url in (
            "postgresql://prod-db.example.net/neurolens_stage",
            "postgresql://staging-db.example.net/neurolens_production",
        ):
            with self.subTest(url=url):
                with self.assertRaises(StagingDatabaseConfigError):
                    load_staging_database_config({
                        "NEUROLENS_ENV": "staging",
                        "NEUROLENS_STAGING_DATABASE_URL": url,
                    })

    def test_repr_redacts_database_credentials(self):
        config = load_staging_database_config({
            "NEUROLENS_ENV": "staging",
            "NEUROLENS_STAGING_DATABASE_URL": "postgresql://user:top-secret@staging-db.example.net/neurolens_stage",
        })
        self.assertNotIn("top-secret", repr(config))
        self.assertEqual(repr(config), "StagingDatabaseConfig(url='<redacted>')")


if __name__ == "__main__":
    unittest.main()
