"""Regression tests for the NeuroSocial PostgreSQL staging runbook."""

from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
RUNBOOK = ROOT / "docs/NEUROSOCIAL_POSTGRESQL_MIGRATION_RUNBOOK.md"


class NeuroSocialPostgresRunbookTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = RUNBOOK.read_text(encoding="utf-8")

    def test_column_level_runtime_reads_use_column_privilege_checks(self):
        self.assertIn(
            "has_column_privilege('neurosocial_runtime', 'neurosocial_identity_links', 'identity_provider', 'SELECT')",
            self.source,
        )
        self.assertIn(
            "has_column_privilege('neurosocial_runtime', 'neurosocial_identity_links', 'external_subject', 'SELECT')",
            self.source,
        )
        self.assertIn(
            "has_column_privilege('neurosocial_runtime', 'neurosocial_identity_links', 'user_id', 'SELECT')",
            self.source,
        )
        self.assertIn(
            "has_column_privilege('neurosocial_runtime', 'neurosocial_identity_links', 'status', 'SELECT')",
            self.source,
        )

    def test_runtime_write_and_sensitive_table_access_are_checked(self):
        for privilege in ("INSERT", "UPDATE", "DELETE"):
            self.assertIn(
                f"has_table_privilege('neurosocial_runtime', 'neurosocial_identity_links', '{privilege}')",
                self.source,
            )
        self.assertIn(
            "has_table_privilege('neurosocial_runtime', 'neurosocial_identity_link_admins', 'SELECT')",
            self.source,
        )
        self.assertIn(
            "has_table_privilege('neurosocial_runtime', 'neurosocial_identity_link_audit', 'SELECT')",
            self.source,
        )

    def test_admin_audit_is_insert_only(self):
        for privilege in ("INSERT", "UPDATE", "DELETE"):
            self.assertIn(
                f"has_table_privilege('neurosocial_identity_admin', 'neurosocial_identity_link_audit', '{privilege}')",
                self.source,
            )

    def test_role_membership_and_ownership_catalog_checks_are_documented(self):
        for fragment in (
            "WITH RECURSIVE role_memberships AS (",
            "JOIN pg_auth_members AS membership ON membership.member = chain.granted_oid",
            "rolsuper, rolcreatedb",
            "rolcreaterole, rolreplication, rolbypassrls",
            "relation.relowner",
            "schema_owner.rolname AS schema_owner",
            "neurosocial_identity_link_audit_audit_id_seq",
            "has_schema_privilege('neurosocial_runtime', current_schema(), 'CREATE')",
            "has_sequence_privilege('neurosocial_identity_admin'",
        ):
            self.assertIn(fragment, self.source)

    def test_fail_closed_role_assertion_gate_is_documented(self):
        for fragment in (
            "DO $",
            "No target schema is selected; set and verify search_path first",
            "trg_neurosocial_identity_audit_immutable",
            "neurosocial_reject_identity_audit_mutation",
            "trigger_function_schema.nspname = target_schema",
            "trigger_function.prorettype = 'trigger'::regtype",
            "Append-only audit trigger is missing, disabled, or misconfigured",
            "IS DISTINCT FROM expected_owner",
            "trigger_row.tgenabled IN ('O', 'A', 'B')",
            "table owner or superuser can still bypass or disable it",
            "RAISE EXCEPTION 'Unsafe attributes on role %'",
            "Dedicated login roles must not inherit or SET ROLE into other roles",
            "Runtime identity-link privileges do not match least-privilege policy",
            "Admin audit privileges do not match insert-only policy",
            "Admin identity-link privileges do not match the restricted column policy",
            "Admin identity-link table privileges are broader than approved column grants",
            "has_column_privilege('neurosocial_runtime'",
            "has_table_privilege('neurosocial_runtime', target_schema || '.neurosocial_identity_links', 'TRUNCATE')",
            "has_column_privilege('neurosocial_identity_admin'",
            "One or more expected tables/sequences are missing",
            "expected_owner text := 'neurosocial_migration_owner'",
        ):
            self.assertIn(fragment, self.source)

    def test_runbook_does_not_claim_hosted_readiness(self):
        self.assertIn("No hosted PostgreSQL provider has been selected or connected", self.source)
        self.assertIn("No database role has been allowlisted", self.source)

    def test_migration_and_role_setup_steps_are_sequential(self):
        migration_section = self.source.split("## Migration order", 1)[1].split("\n## ", 1)[0]
        numbered_steps = [
            int(line.split(".", 1)[0])
            for line in migration_section.splitlines()
            if line[:1].isdigit() and ". " in line
        ]
        # Later in this long section, an unrelated backup instruction is
        # also numbered "14."; validate the ordered migration/setup sequence.
        self.assertEqual(numbered_steps[:17], list(range(1, 18)))
        self.assertIn("grants in steps 13–16 only", migration_section)


if __name__ == "__main__":
    unittest.main()
