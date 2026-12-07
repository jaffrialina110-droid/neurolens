"""Keep the Supabase RLS design inventory aligned with source-level schema audits."""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MATRIX = ROOT / "docs" / "SUPABASE_RLS_POLICY_MATRIX.md"
AUDIT = ROOT / "docs" / "SUPABASE_RLS_SCHEMA_RECONCILIATION.md"


def declared_tables(path):
    source = path.read_text(encoding="utf-8")
    return {
        match.group(1)
        for match in re.finditer(
            r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?[\"'`]?([A-Za-z_][A-Za-z0-9_]*)",
            source,
            flags=re.IGNORECASE,
        )
    }


class SupabaseRlsInventoryDocumentationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.matrix = MATRIX.read_text(encoding="utf-8")
        cls.audit = AUDIT.read_text(encoding="utf-8")

    def test_matrix_links_to_schema_reconciliation_audit(self):
        self.assertIn("SUPABASE_RLS_SCHEMA_RECONCILIATION.md", self.matrix)

    def test_sensitive_legacy_tables_are_explicitly_covered(self):
        for table in (
            "personal_healing_entries", "ebook_chapters", "journal_vault",
            "private_vault_lockouts", "login_rate_limits", "audit_logs",
            "staff_members", "staff_tasks", "research_projects",
            "extension_registry", "schema_migrations",
        ):
            with self.subTest(table=table):
                self.assertIn(table, self.audit)

    def test_neurosocial_tables_are_marked_as_future_unwired(self):
        self.assertIn("future/unwired", self.audit)
        for table in (
            "friend_request_preferences", "friend_requests",
            "friend_request_events", "friend_reports", "friendships",
            "friend_blocks", "friend_game_sessions",
        ):
            with self.subTest(table=table):
                self.assertIn(table, self.audit)

    def test_phase_one_identity_family_is_explicitly_separate(self):
        self.assertIn("Isolated Phase 1 SQLite schema family", self.audit)
        self.assertIn("do not merge", self.audit.lower())
        self.assertIn("INTEGER auto-increment user IDs", self.audit)
        for table in (
            "user_profiles", "posts", "comments", "reactions",
            "journal_entries", "appointments", "activity_log", "research_notes",
        ):
            with self.subTest(table=table):
                self.assertIn(table, self.audit)

    def test_unresolved_schema_items_remain_migration_blockers(self):
        self.assertIn("declared more than once", self.audit)
        self.assertIn("appointment_requests", self.audit)
        self.assertIn("metadata-encryption migration state", self.audit)
        self.assertIn("**HOLD.", self.audit)

    def test_ebook_synthetic_repository_coverage_is_documented(self):
        self.assertIn("tests/test_ebook_metadata_migration.py", self.audit)
        self.assertIn("tests/test_ebook_repository.py", self.audit)
        self.assertIn("in-memory SQLite databases", self.audit)
        self.assertIn("wrong-key fail-closed behavior", self.audit)
        self.assertIn("migration-error fail-closed loading", self.audit)

    def test_appointment_synthetic_runtime_coverage_is_documented(self):
        self.assertIn("tests/test_appointment_schema_runtime.py", self.audit)
        self.assertIn("disposable temporary SQLite databases", self.audit)
        self.assertIn("hosted/runtime schema", self.audit)

    def test_appointment_schema_drift_is_explicitly_blocked(self):
        self.assertIn("INTEGER PRIMARY KEY", self.audit)
        self.assertIn("TEXT id", self.audit)
        for column in ("message", "fee", "payment_status", "appointment_status"):
            with self.subTest(column=column):
                self.assertIn(column, self.audit)

    def test_audit_does_not_claim_database_or_policy_deployment(self):
        self.assertIn("no database was opened", self.audit)
        self.assertIn("no SQL was executed", self.audit)
        self.assertIn("**HOLD.", self.audit)

    def test_documented_legacy_tables_match_source_declarations(self):
        sources = (
            ROOT / "app.py",
            ROOT / "modules" / "ebook_repository.py",
        )
        source_tables = set().union(*(declared_tables(path) for path in sources))
        for table in source_tables:
            with self.subTest(table=table):
                self.assertIn(f"`{table}`", self.audit)


if __name__ == "__main__":
    unittest.main()
