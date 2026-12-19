"""Owner authorization tests for professional application review."""
import sqlite3
import unittest

from modules.professional_portal import (
    list_applications_for_owner,
    list_professional_review_audit,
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
            CREATE TABLE secure_appointment_requests (
                request_id TEXT PRIMARY KEY,
                patient_user_id TEXT NOT NULL,
                professional_user_id TEXT NOT NULL,
                preferred_date TEXT NOT NULL,
                preferred_time TEXT NOT NULL,
                scheduling_note TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'Pending',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                cancel_reason TEXT NOT NULL DEFAULT '',
                reschedule_date TEXT,
                reschedule_time TEXT,
                reschedule_status TEXT NOT NULL DEFAULT ''
            );
            INSERT INTO secure_appointment_requests (
                request_id, patient_user_id, professional_user_id,
                preferred_date, preferred_time, status
            ) VALUES ('appt-1', 'patient-1', 'pro-1', '2027-01-10', 'Morning', 'Pending');
            INSERT INTO secure_appointment_requests (
                request_id, patient_user_id, professional_user_id,
                preferred_date, preferred_time, status
            ) VALUES ('appt-2', 'patient-2', 'pro-1', '2027-01-11', 'Afternoon', 'Accepted');
            CREATE TABLE professional_review_audit (
                audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
                application_id INTEGER NOT NULL,
                owner_user_id TEXT NOT NULL,
                owner_email TEXT NOT NULL,
                previous_status TEXT NOT NULL,
                new_status TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE appointment_status_history (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                request_id TEXT NOT NULL,
                actor_user_id TEXT NOT NULL,
                event_type TEXT NOT NULL,
                previous_status TEXT NOT NULL DEFAULT '',
                new_status TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE appointment_notifications (
                notification_id INTEGER PRIMARY KEY AUTOINCREMENT,
                recipient_user_id TEXT NOT NULL,
                request_id TEXT NOT NULL,
                message TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                read_at TEXT
            );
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


    def test_owner_review_update_writes_audit_event(self):
        owner = {"id": "owner-1", "email": "owner@example.com"}
        changed = update_application_review(
            1, "Rejected", "Credentials could not be confirmed.",
            self.factory, owner, "owner@example.com",
        )
        self.assertTrue(changed)
        rows = list_professional_review_audit(owner, "owner@example.com", self.factory)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["previous_status"], "Pending review")
        self.assertEqual(rows[0]["new_status"], "Rejected")
        self.assertEqual(rows[0]["owner_user_id"], "owner-1")

    def test_non_owner_cannot_read_review_audit(self):
        with self.assertRaises(PermissionError):
            list_professional_review_audit(
                {"id": "other", "email": "other@example.com"},
                "owner@example.com",
                self.factory,
            )


    def test_owner_can_suspend_professional_and_audit_transition(self):
        owner = {"id": "owner-1", "email": "owner@example.com"}
        changed = update_application_review(
            1, "Suspended", "Temporary access suspension.",
            self.factory, owner, "owner@example.com",
        )
        self.assertTrue(changed)
        conn = self.factory()
        try:
            status = conn.execute(
                "SELECT status FROM professional_applications WHERE id = 1"
            ).fetchone()["status"]
        finally:
            conn.close()
        self.assertEqual(status, "Suspended")
        audit = list_professional_review_audit(owner, "owner@example.com", self.factory)
        self.assertEqual(audit[0]["previous_status"], "Pending review")
        self.assertEqual(audit[0]["new_status"], "Suspended")


    def test_suspension_marks_pending_and_accepted_appointments_unavailable(self):
        owner = {"id": "owner-1", "email": "owner@example.com"}
        changed = update_application_review(
            1, "Suspended", "Temporary suspension.",
            self.factory, owner, "owner@example.com",
        )
        self.assertTrue(changed)
        conn = self.factory()
        try:
            row = conn.execute(
                "SELECT status, cancel_reason, reschedule_status "
                "FROM secure_appointment_requests WHERE request_id='appt-1'"
            ).fetchone()
        finally:
            conn.close()
        self.assertEqual(row["status"], "Professional unavailable")
        self.assertEqual(row["cancel_reason"], "Professional account unavailable")
        self.assertEqual(row["reschedule_status"], "Unavailable")
        conn = self.factory()
        try:
            history = conn.execute(
                "SELECT actor_user_id, event_type, previous_status, new_status "
                "FROM appointment_status_history WHERE request_id='appt-1'"
            ).fetchall()
            notice = conn.execute(
                "SELECT recipient_user_id, message FROM appointment_notifications "
                "WHERE request_id='appt-1'"
            ).fetchone()
        finally:
            conn.close()
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["actor_user_id"], "owner-1")
        self.assertEqual(history[0]["event_type"], "Professional account suspended")
        self.assertEqual(history[0]["previous_status"], "Pending")
        self.assertEqual(history[0]["new_status"], "Professional unavailable")
        self.assertEqual(notice["recipient_user_id"], "patient-1")
        self.assertIn("suspended", notice["message"])
        conn = self.factory()
        try:
            all_events = conn.execute(
                "SELECT request_id, previous_status, new_status "
                "FROM appointment_status_history ORDER BY request_id"
            ).fetchall()
            all_notices = conn.execute(
                "SELECT recipient_user_id FROM appointment_notifications "
                "ORDER BY recipient_user_id"
            ).fetchall()
            second_status = conn.execute(
                "SELECT status FROM secure_appointment_requests WHERE request_id='appt-2'"
            ).fetchone()["status"]
        finally:
            conn.close()
        self.assertEqual(len(all_events), 2)
        self.assertEqual(
            [(row["request_id"], row["previous_status"], row["new_status"]) for row in all_events],
            [
                ("appt-1", "Pending", "Professional unavailable"),
                ("appt-2", "Accepted", "Professional unavailable"),
            ],
        )
        self.assertEqual([row["recipient_user_id"] for row in all_notices], ["patient-1", "patient-2"])
        self.assertEqual(second_status, "Professional unavailable")

    def test_reactivation_requires_independent_credential_confirmation(self):
        owner = {"id": "owner-1", "email": "owner@example.com"}
        update_application_review(
            1, "Suspended", "Suspended.", self.factory, owner, "owner@example.com",
        )
        with self.assertRaisesRegex(ValueError, "independently"):
            update_application_review(
                1, "Verified", "Rechecked.", self.factory, owner, "owner@example.com",
                verification_confirmed=False,
            )
        self.assertTrue(update_application_review(
            1, "Verified", "Credentials rechecked.", self.factory, owner,
            "owner@example.com", verification_confirmed=True,
        ))

    def test_verification_still_requires_independent_check_confirmation(self):
        with self.assertRaisesRegex(ValueError, "independently"):
            update_application_review(
                1, "Verified", "Checked", self.factory,
                {"id": "owner-1", "email": "owner@example.com"},
                "owner@example.com",
            )


if __name__ == "__main__":
    unittest.main()
