"""Contract tests for explicit NeuroSocial external identity-link migration."""

from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
MIGRATION = ROOT / "migrations/postgresql/004_neurosocial_identity_links.sql"


class NeuroSocialIdentityLinkMigrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = MIGRATION.read_text(encoding="utf-8")

    def test_links_are_scoped_to_legacy_app_provider(self):
        self.assertIn("CHECK (identity_provider = 'legacy_app')", self.source)
        self.assertIn("PRIMARY KEY (identity_provider, external_subject)", self.source)

    def test_external_subject_and_target_account_are_unique(self):
        self.assertIn("UNIQUE (identity_provider, user_id)", self.source)
        self.assertIn("REFERENCES users(id) ON DELETE CASCADE", self.source)

    def test_revocation_state_is_explicit_and_consistent(self):
        self.assertIn("CHECK (status IN ('active', 'revoked'))", self.source)
        self.assertIn("(status = 'active' AND revoked_at IS NULL)", self.source)
        self.assertIn("(status = 'revoked' AND revoked_at IS NOT NULL)", self.source)

    def test_migration_does_not_provision_or_copy_user_accounts(self):
        self.assertNotIn("INSERT INTO users", self.source)
        self.assertNotIn("UPDATE users", self.source)
        self.assertNotIn("CREATE TABLE users", self.source)

    def test_no_browser_identity_or_automatic_id_conversion(self):
        self.assertIn("a user ID supplied by a browser", self.source)
        self.assertNotIn("CAST(", self.source)

    def test_identity_links_are_not_publicly_accessible_by_default(self):
        self.assertIn(
            "REVOKE ALL ON neurosocial_identity_links FROM PUBLIC",
            self.source,
        )


if __name__ == "__main__":
    unittest.main()
