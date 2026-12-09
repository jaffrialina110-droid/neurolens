"""Guard the non-executable account-closure design contract."""
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DESIGN = (
    ROOT / "docs" / "ACCOUNT_CLOSURE_SERVICE_DESIGN.md"
).read_text(encoding="utf-8")


class AccountClosureServiceDesignTests(unittest.TestCase):
    def test_design_is_not_authorization_to_delete_or_deploy(self):
        self.assertIn("design only; not implemented", DESIGN)
        self.assertIn("does not:", DESIGN)
        self.assertIn("**Current decision: HOLD.**", DESIGN)
        self.assertIn("No account-closure code, schema migration", DESIGN)

    def test_lifecycle_revokes_access_before_destructive_processing(self):
        lifecycle = (
            "`REQUESTED` → `REAUTHENTICATED` → `ACCESS_REVOKED` "
            "→ `DISPOSITION_PENDING`"
        )
        self.assertIn(lifecycle, DESIGN)
        self.assertIn("incrementing `session_generation`", DESIGN)
        self.assertIn("preserve the revoked state", DESIGN)

    def test_privacy_and_transaction_safeguards_are_explicit(self):
        for required in (
            "Owner and staff accounts",
            "single transaction",
            "Idempotent retry",
            "Ownership-scoped predicates",
            "private vault material",
            "byte-for-byte unchanged",
            "mid-transaction exceptions",
            "non-sensitive operational error code",
        ):
            with self.subTest(required=required):
                self.assertIn(required, DESIGN)

    def test_backup_restore_and_external_retention_are_release_gates(self):
        self.assertIn("BACKUP_RETENTION_PENDING", DESIGN)
        self.assertIn("restore suppression", DESIGN)
        self.assertIn("Backup/restore tests", DESIGN)
        self.assertIn("third-party processor handling", DESIGN)

    def test_disposition_is_a_review_register_not_delete_all_policy(self):
        self.assertIn("not approved deletion instructions", DESIGN)
        for table in (
            "ai_conversations",
            "personal_healing_entries",
            "journal_vault",
            "appointment_requests",
            "audit_logs",
            "staff_tasks",
            "research_projects",
        ):
            with self.subTest(table=table):
                self.assertIn(f"`{table}`", DESIGN)


if __name__ == "__main__":
    unittest.main()
