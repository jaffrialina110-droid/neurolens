"""Guard the NeuroSocial backup/restore rehearsal safety contract."""

from pathlib import Path
import unittest


DOC = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "NEUROSOCIAL_POSTGRESQL_BACKUP_RESTORE_REHEARSAL.md"
)


class NeuroSocialBackupRestoreRunbookTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = DOC.read_text(encoding="utf-8")

    def test_rehearsal_requires_isolated_synthetic_restore(self):
        for phrase in (
            "separate empty target",
            "Never restore into production",
            "synthetic test accounts",
            "Do not export production users",
            "remained isolated",
        ):
            self.assertIn(phrase, self.text)

    def test_rehearsal_requires_recovery_objectives_and_measurement(self):
        for phrase in (
            "Recovery Point Objective (RPO)",
            "Recovery Time Objective (RTO)",
            "Do not invent or assume RPO/RTO values",
            "Backup creation start/end and duration",
            "Restore start/end and duration",
        ):
            self.assertIn(phrase, self.text)

    def test_rehearsal_requires_integrity_security_and_signoff(self):
        for phrase in (
            "cryptographic checksum",
            "append-only audit trigger",
            "global and schema-specific default privileges",
            "two-account test plan",
            "authorized reviewer signs off",
            "No hosted staging backup, restore, PITR, or RPO/RTO result is currently verified",
        ):
            self.assertIn(phrase, self.text)


if __name__ == "__main__":
    unittest.main()
