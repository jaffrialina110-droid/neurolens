"""Contract tests for audited NeuroSocial identity-link administration migration."""

from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
MIGRATION = ROOT / "migrations/postgresql/005_neurosocial_identity_link_admin.sql"


class NeuroSocialIdentityAdminMigrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = MIGRATION.read_text(encoding="utf-8")

    def test_admin_allowlist_is_keyed_by_database_role(self):
        self.assertIn("db_role NAME PRIMARY KEY", self.source)
        self.assertIn("active BOOLEAN NOT NULL DEFAULT TRUE", self.source)
        self.assertIn("added_by NAME NOT NULL DEFAULT session_user", self.source)

    def test_audit_records_capture_actor_approval_and_verification(self):
        for field in (
            "event_type TEXT NOT NULL",
            "external_subject TEXT NOT NULL",
            "user_id TEXT NOT NULL",
            "actor_db_role NAME NOT NULL",
            "approval_reference TEXT NOT NULL",
            "verification_method TEXT NOT NULL",
            "occurred_at TIMESTAMPTZ NOT NULL",
        ):
            self.assertIn(field, self.source)

    def test_audit_is_append_only_for_update_and_delete(self):
        self.assertIn("BEFORE UPDATE OR DELETE ON neurosocial_identity_link_audit", self.source)
        self.assertIn("RAISE EXCEPTION 'NeuroSocial identity-link audit records are append-only'", self.source)

    def test_migration_does_not_create_roles_or_grant_runtime_privileges(self):
        self.assertNotRegex(self.source, r"(?im)^\s*CREATE\s+ROLE\b")
        self.assertNotRegex(self.source, r"(?im)^\s*GRANT\b")

    def test_audit_trigger_function_execution_is_not_public(self):
        self.assertIn(
            "REVOKE ALL ON FUNCTION neurosocial_reject_identity_audit_mutation() FROM PUBLIC",
            self.source,
        )

    def test_admin_and_audit_tables_are_not_publicly_granted(self):
        self.assertIn("REVOKE ALL ON neurosocial_identity_link_admins FROM PUBLIC", self.source)
        self.assertIn("REVOKE ALL ON neurosocial_identity_link_audit FROM PUBLIC", self.source)


if __name__ == "__main__":
    unittest.main()
