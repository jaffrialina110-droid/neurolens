"""Keep the Supabase RLS design inventory aligned with source-level schema audits."""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MATRIX = ROOT / "docs" / "SUPABASE_RLS_POLICY_MATRIX.md"
AUDIT = ROOT / "docs" / "SUPABASE_RLS_SCHEMA_RECONCILIATION.md"


class SupabaseRlsInventoryDocumentationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.matrix = MATRIX.read_text(encoding="utf-8")
        cls.audit = AUDIT.read_text(encoding="utf-8")

    def test_matrix_links_to_schema_reconciliation_audit(self):
        self.assertIn("SUPABASE_RLS_SCHEMA_RECONCILIATION.md", self.matrix)

    def test_sensitive_legacy_tables_are_explicitly_covered(self):
        for table in (
            "personal_healing_entries",
            "journal_vault",
            "private_vault_lockouts",
            "login_rate_limits",
            "audit_logs",
            "staff_members",
            "staff_tasks",
            "research_projects",
            "extension_registry",
            "schema_migrations",
        ):
            with self.subTest(table=table):
                self.assertIn(table, self.audit)

    def test_neurosocial_tables_are_marked_as_future_unwired(self):
        self.assertIn("future/unwired", self.audit)
        for table in (
            "friend_request_preferences",
            "friend_requests",
            "friend_request_events",
            "friend_reports",
            "friendships",
            "friend_blocks",
            "friend_game_sessions",
        ):
            with self.subTest(table=table):
                self.assertIn(table, self.audit)

    def test_phase_one_identity_family_is_explicitly_separate(self):
        self.assertIn("Isolated Phase 1 SQLite schema family", self.audit)
        self.assertIn("do not merge", self.audit.lower())
        self.assertIn("INTEGER auto-increment user IDs", self.audit)
        for table in (
            "user_profiles",
            "posts",
            "comments",
            "reactions",
            "journal_entries",
            "appointments",
            "activity_log",
            "research_notes",
        ):
            with self.subTest(table=table):
                self.assertIn(table, self.audit)

    def test_unresolved_schema_items_remain_migration_blockers(self):
        self.assertIn("declared more than once", self.audit)
        self.assertIn("appointment_requests", self.audit)
        self.assertIn("ebook_chapters", self.audit)
        self.assertIn("**HOLD.", self.audit)

    def test_audit_does_not_claim_database_or_policy_deployment(self):
        self.assertIn("no database was opened", self.audit)
        self.assertIn("no SQL was executed", self.audit)
        self.assertIn("**HOLD.", self.audit)


if __name__ == "__main__":
    unittest.main()
