"""Keep the staging migration runbook aligned with PostgreSQL migrations."""

from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
RUNBOOK = ROOT / "docs" / "NEUROSOCIAL_POSTGRESQL_MIGRATION_RUNBOOK.md"
TWO_ACCOUNT_PLAN = ROOT / "docs" / "NEUROSOCIAL_TWO_ACCOUNT_STAGING_TEST_PLAN.md"
BACKUP_REHEARSAL = ROOT / "docs" / "NEUROSOCIAL_POSTGRESQL_BACKUP_RESTORE_REHEARSAL.md"


class NeuroSocialMigrationRunbookTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = RUNBOOK.read_text(encoding="utf-8")

    def test_manual_command_template_includes_all_migrations_in_order(self):
        expected = [
            "001_neurosocial_friend_graph.sql",
            "002_neurosocial_friend_games.sql",
            "003_neurosocial_blocked_game_cancellation.sql",
            "004_neurosocial_identity_links.sql",
            "005_neurosocial_identity_link_admin.sql",
            "006_neurosocial_friend_mutes.sql",
            "007_neurosocial_friend_game_integrity.sql",
            "008_neurosocial_report_moderation.sql",
            "009_neurosocial_report_moderation_functions.sql",
        ]
        positions = [self.text.index(name) for name in expected]
        self.assertEqual(positions, sorted(positions))

    def test_two_account_plan_requires_all_nine_migrations(self):
        plan = TWO_ACCOUNT_PLAN.read_text(encoding="utf-8")
        self.assertIn("PostgreSQL migrations 001–009 are applied in order", plan)
        self.assertIn("migration 007 enforces participant-specific game payload and score/status integrity", plan)

    def test_backup_restore_rehearsal_uses_all_nine_migrations(self):
        rehearsal = BACKUP_REHEARSAL.read_text(encoding="utf-8")
        self.assertIn("migrations 001–009", rehearsal)
        self.assertNotIn("migrations 001–007", rehearsal)

    def test_identity_role_gate_checks_memberships_and_elevated_attributes(self):
        for required in (
            "rolsuper", "rolcreatedb", "rolcreaterole", "rolreplication",
            "rolbypassrls", "pg_auth_members",
            "Dedicated login roles must not inherit or SET ROLE into other roles",
        ):
            self.assertIn(required, self.text)

    def test_identity_role_gate_checks_least_privilege_and_audit_protection(self):
        for required in (
            "Runtime identity-link privileges do not match least-privilege policy",
            "Admin identity-link privileges do not match the restricted column policy",
            "Admin audit privileges do not match insert-only policy",
            "target_schema || '.users', 'SELECT'",
            "target_schema || '.neurosocial_identity_link_audit', 'SELECT'",
            "target_schema || '.neurosocial_identity_link_admins', 'UPDATE'",
            "target_schema || '.neurosocial_identity_link_audit', 'TRUNCATE'",
            "Append-only audit trigger is missing, disabled, or misconfigured",
            "Audit trigger function execution must not be granted to PUBLIC or application roles",
            "PUBLIC must not have CREATE privilege on the target schema",
            "Global or target-schema default privileges must not grant access to PUBLIC or application roles",
            "default_acl.defaclnamespace = 0",
            "default_owner.rolname = expected_owner",
            "NOT has_schema_privilege('neurosocial_identity_admin', target_schema, 'USAGE')",
            "pg_default_acl",
            "Object % has unexpected owner %",
        ):
            self.assertIn(required, self.text)

    def test_report_moderation_uses_security_definer_functions_only(self):
        migration = ROOT / "migrations" / "postgresql" / "009_neurosocial_report_moderation_functions.sql"
        sql = migration.read_text(encoding="utf-8")
        for required in (
            "SECURITY DEFINER",
            "SET search_path = pg_catalog",
            "session_user::name",
            "neurosocial_list_pending_reports",
            "neurosocial_review_report",
            "REVOKE ALL ON FUNCTION",
            "FOR UPDATE",
            "INSERT INTO",
        ):
            self.assertIn(required, sql)
        self.assertIn("REVOKE ALL ON friend_reports FROM neurosocial_report_moderator", self.text)
        self.assertIn("GRANT EXECUTE ON FUNCTION neurosocial_review_report", self.text)

    def test_runbook_keeps_hosted_staging_claims_blocked(self):
        self.assertIn("No hosted PostgreSQL provider has been selected", self.text)
        self.assertIn("No hosted staging two-account test", self.text)
        self.assertIn("are not wired into the Streamlit UI", self.text)
        self.assertIn("No app entry-point wiring", self.text)
        self.assertIn("NEUROSOCIAL_POSTGRESQL_BACKUP_RESTORE_REHEARSAL.md", self.text)


if __name__ == "__main__":
    unittest.main()
