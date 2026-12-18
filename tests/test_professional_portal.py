"""Owner authorization tests for professional application review."""
import sqlite3
import unittest

from modules.professional_portal import (
    list_applications_for_owner,
    update_application_review,
)


class ProfessionalPortalOwnerTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:neurolens_professional_test_{id(self)}?mode=memory&cache=shared"
        self.anchor = sqlite3.connect(self.db_uri, uri=True)
        self.anchor.row_factory = sqlite3.Row
        self.anchor.executescript("""
            CREATE TABLE professional_applications (
                id INTEGER PRIMARY KEY,
                user_id TEXT NOT NULL,
                professional_type TEXT NOT NULL,
                full_name TEXT NOT NULL,
                qualifications TEXT NOT NULL,
                institution TEXT NOT NULL,
                issuing_body TEXT,
                country TEXT NOT NULL,
                practice_scope TEXT NOT NULL,
                status TEXT NOT NULL,
                submitted_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                review_note TEXT NOT NULL DEFAULT ''
            );
            INSERT INTO professional_applications (
                id, user_id, professional_type, full_name, qualifications,
                institution, issuing_body, country, practice_scope, status
            ) VALUES (1, 'pro-1', 'Doctor', 'Test Professional', 'MBBS',
                      'Clinic', '', 'PK', 'General practice', 'Pending review');
        """)
        self.anchor.commit()

    def tearDown(self):
        self.anchor.close()

    def factory(self):
        conn = sqlite3.connect(self.db_uri, uri=True)
        conn.row_factory = sqlite3.Row
        return conn

    def test_non_owner_cannot_list_applications(self):
        with self.assertRaises(PermissionError):
            list_applications_for_owner(
                {"id": "u2", "email": "other@example.com"},
                "owner@example.com",
                self.factory,
            )

    def test_non_owner_cannot_change_review_status(self):
        with self.assertRaises(PermissionError):
            update_application_review(
                1, "Rejected", "No", self.factory,
                {"id": "u2", "email": "other@example.com"},
                "owner@example.com",
            )

    def test_configured_owner_can_update_non_verification_status(self):
        changed = update_application_review(
            1, "More information requested", "Please clarify credentials.",
            self.factory,
            {"id": "owner-1", "email": "OWNER@example.com"},
            "owner@example.com",
        )
        self.assertTrue(changed)

    def test_verification_still_requires_independent_check_confirmation(self):
        with self.assertRaisesRegex(ValueError, "independently"):
            update_application_review(
                1, "Verified", "Checked", self.factory,
                {"id": "owner-1", "email": "owner@example.com"},
                "owner@example.com",
            )


if __name__ == "__main__":
    unittest.main()
