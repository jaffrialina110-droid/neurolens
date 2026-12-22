"""Authorization and privacy tests for patient-controlled consent records.

Run with: python -m unittest discover -s tests -v
Uses isolated in-memory SQLite; no real patient information is used.
"""
import json
import sqlite3
import unittest
from datetime import date, timedelta

from modules.patient_consent import (
    grant_consent,
    has_active_consent,
    init_consent_tables,
    list_patient_consents,
    list_professional_consents,
    revoke_patient_consent,
)


class PatientConsentPrivacyTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:neurolens_consent_test_{id(self)}?mode=memory&cache=shared"
        self.anchor = sqlite3.connect(self.db_uri, uri=True)
        self.anchor.row_factory = sqlite3.Row
        self.anchor.executescript("""
            CREATE TABLE users (
                id TEXT PRIMARY KEY,
                active INTEGER NOT NULL DEFAULT 1
            );
            CREATE TABLE professional_applications (
                user_id TEXT PRIMARY KEY,
                full_name TEXT NOT NULL,
                professional_type TEXT NOT NULL,
                qualifications TEXT,
                institution TEXT,
                country TEXT,
                status TEXT NOT NULL
            );
            INSERT INTO users(id, active) VALUES
                ('patient-a', 1), ('patient-b', 1),
                ('doctor-a', 1), ('doctor-b', 1);
            INSERT INTO professional_applications(
                user_id, full_name, professional_type, qualifications,
                institution, country, status
            ) VALUES
                ('doctor-a', 'Doctor A', 'Doctor', 'MBBS', 'Clinic A', 'PK', 'Verified'),
                ('doctor-b', 'Doctor B', 'Doctor', 'MBBS', 'Clinic B', 'PK', 'Verified');
        """)
        self.anchor.commit()
        init_consent_tables(self.factory)

    def tearDown(self):
        self.anchor.close()

    def factory(self):
        conn = sqlite3.connect(self.db_uri, uri=True)
        conn.row_factory = sqlite3.Row
        return conn

    def grant(self, patient, doctor):
        return grant_consent(
            patient,
            doctor,
            ["appointment_coordination", "recovery_goals"],
            date.today() + timedelta(days=30),
            self.factory,
        )

    def test_patient_listing_is_scoped_to_that_patient(self):
        self.grant("patient-a", "doctor-a")
        self.grant("patient-b", "doctor-b")

        patient_a_records = list_patient_consents("patient-a", self.factory)
        patient_b_records = list_patient_consents("patient-b", self.factory)

        self.assertEqual(len(patient_a_records), 1)
        self.assertEqual(patient_a_records[0]["professional_user_id"], "doctor-a")
        self.assertEqual(len(patient_b_records), 1)
        self.assertEqual(patient_b_records[0]["professional_user_id"], "doctor-b")

    def test_professional_view_contains_no_patient_identity_or_record_content(self):
        self.grant("patient-a", "doctor-a")
        self.grant("patient-b", "doctor-b")

        records = list_professional_consents("doctor-a", self.factory)
        self.assertEqual(len(records), 1)
        self.assertNotIn("patient_user_id", records[0])
        self.assertNotIn("patient_name", records[0])
        self.assertNotIn("journal_text", records[0])
        self.assertNotIn("checkin_notes", records[0])
        self.assertEqual(
            json.loads(records[0]["purposes_json"]),
            ["appointment_coordination", "recovery_goals"],
        )

    def test_active_consent_authorizes_only_the_selected_purpose(self):
        self.grant("patient-a", "doctor-a")
        self.assertTrue(
            has_active_consent("patient-a", "doctor-a", "recovery_goals", self.factory)
        )
        self.assertFalse(
            has_active_consent("patient-a", "doctor-a", "recovery_summary", self.factory)
        )
        self.assertFalse(
            has_active_consent("patient-b", "doctor-a", "recovery_goals", self.factory)
        )
        self.assertFalse(
            has_active_consent("patient-a", "doctor-b", "recovery_goals", self.factory)
        )

    def test_revoked_or_expired_consent_does_not_authorize_access(self):
        consent_id = self.grant("patient-a", "doctor-a")
        self.assertTrue(
            has_active_consent("patient-a", "doctor-a", "recovery_goals", self.factory)
        )
        self.assertTrue(revoke_patient_consent(consent_id, "patient-a", self.factory))
        self.assertFalse(
            has_active_consent("patient-a", "doctor-a", "recovery_goals", self.factory)
        )

        self.grant("patient-b", "doctor-b")
        self.assertFalse(
            has_active_consent(
                "patient-b", "doctor-b", "recovery_goals", self.factory,
                today=date.today() + timedelta(days=31),
            )
        )

    def test_consent_does_not_authorize_when_professional_is_unverified_or_inactive(self):
        self.grant("patient-a", "doctor-a")
        conn = self.factory()
        try:
            conn.execute(
                "UPDATE professional_applications SET status = 'Rejected' WHERE user_id = 'doctor-a'"
            )
            conn.commit()
        finally:
            conn.close()
        self.assertFalse(
            has_active_consent("patient-a", "doctor-a", "recovery_goals", self.factory)
        )

        conn = self.factory()
        try:
            conn.execute(
                "UPDATE professional_applications SET status = 'Verified' WHERE user_id = 'doctor-a'"
            )
            conn.execute("UPDATE users SET active = 0 WHERE id = 'doctor-a'")
            conn.commit()
        finally:
            conn.close()
        self.assertFalse(
            has_active_consent("patient-a", "doctor-a", "recovery_goals", self.factory)
        )

    def test_another_patient_cannot_revoke_consent(self):
        consent_id = self.grant("patient-a", "doctor-a")

        changed = revoke_patient_consent(consent_id, "patient-b", self.factory)
        self.assertFalse(changed)
        self.assertEqual(len(list_patient_consents("patient-a", self.factory)), 1)
        self.assertEqual(
            list_patient_consents("patient-a", self.factory)[0]["status"],
            "Active",
        )

    def test_owner_patient_can_revoke_and_audit_event_is_recorded(self):
        consent_id = self.grant("patient-a", "doctor-a")

        changed = revoke_patient_consent(consent_id, "patient-a", self.factory)
        self.assertTrue(changed)
        records = list_patient_consents("patient-a", self.factory)
        self.assertEqual(records[0]["status"], "Revoked")

        conn = self.factory()
        try:
            events = conn.execute(
                "SELECT event_type FROM patient_consent_audit WHERE consent_id = ?",
                (consent_id,),
            ).fetchall()
            self.assertEqual([row["event_type"] for row in events], ["Granted", "Revoked"])
        finally:
            conn.close()



    def test_existing_consent_is_marked_unavailable_after_professional_deactivation(self):
        self.grant("patient-a", "doctor-a")
        conn = self.factory()
        try:
            conn.execute("UPDATE users SET active = 0 WHERE id = 'doctor-a'")
            conn.commit()
        finally:
            conn.close()

        records = list_patient_consents("patient-a", self.factory)
        self.assertEqual(records[0]["status"], "Professional unavailable")

    def test_existing_consent_is_marked_unavailable_after_verification_revoked(self):
        self.grant("patient-a", "doctor-a")
        conn = self.factory()
        try:
            conn.execute(
                "UPDATE professional_applications SET status = 'Rejected' WHERE user_id = 'doctor-a'"
            )
            conn.commit()
        finally:
            conn.close()

        records = list_patient_consents("patient-a", self.factory)
        self.assertEqual(records[0]["status"], "Professional unavailable")

    def test_unverified_or_inactive_professional_cannot_list_consent_metadata(self):
        self.grant("patient-a", "doctor-a")
        conn = self.factory()
        try:
            conn.execute(
                "UPDATE professional_applications SET status = 'Rejected' WHERE user_id = 'doctor-a'"
            )
            conn.commit()
        finally:
            conn.close()
        self.assertEqual(list_professional_consents("doctor-a", self.factory), [])

        conn = self.factory()
        try:
            conn.execute(
                "UPDATE professional_applications SET status = 'Verified' WHERE user_id = 'doctor-a'"
            )
            conn.execute("UPDATE users SET active = 0 WHERE id = 'doctor-a'")
            conn.commit()
        finally:
            conn.close()
        self.assertEqual(list_professional_consents("doctor-a", self.factory), [])
        self.assertEqual(list_professional_consents("", self.factory), [])

    def test_inactive_verified_professional_cannot_receive_consent(self):
        conn = self.factory()
        try:
            conn.execute("UPDATE users SET active = 0 WHERE id = 'doctor-a'")
            conn.commit()
        finally:
            conn.close()

        with self.assertRaisesRegex(ValueError, "verified professional"):
            self.grant("patient-a", "doctor-a")

    def test_inactive_patient_cannot_grant_consent(self):
        conn = self.factory()
        try:
            conn.execute("UPDATE users SET active = 0 WHERE id = 'patient-a'")
            conn.commit()
        finally:
            conn.close()

        with self.assertRaisesRegex(ValueError, "active patient account"):
            self.grant("patient-a", "doctor-a")

    def test_unverified_professional_cannot_receive_consent(self):
        conn = self.factory()
        try:
            conn.execute(
                "UPDATE professional_applications SET status = 'Pending review' WHERE user_id = 'doctor-a'"
            )
            conn.commit()
        finally:
            conn.close()

        with self.assertRaisesRegex(ValueError, "verified professional"):
            self.grant("patient-a", "doctor-a")


    def test_consent_audit_events_are_append_only(self):
        consent_id = self.grant("patient-a", "doctor-a")
        conn = self.factory()
        try:
            event_id = conn.execute(
                "SELECT event_id FROM patient_consent_audit WHERE consent_id = ?",
                (consent_id,),
            ).fetchone()["event_id"]
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(
                    "UPDATE patient_consent_audit SET event_type = 'Revoked' WHERE event_id = ?",
                    (event_id,),
                )
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(
                    "DELETE FROM patient_consent_audit WHERE event_id = ?",
                    (event_id,),
                )
        finally:
            conn.close()

    def test_repeated_revocation_does_not_duplicate_audit_event(self):
        consent_id = self.grant("patient-a", "doctor-a")
        self.assertTrue(revoke_patient_consent(consent_id, "patient-a", self.factory))
        self.assertFalse(revoke_patient_consent(consent_id, "patient-a", self.factory))
        conn = self.factory()
        try:
            events = conn.execute(
                "SELECT event_type FROM patient_consent_audit WHERE consent_id = ? ORDER BY rowid",
                (consent_id,),
            ).fetchall()
            self.assertEqual([row["event_type"] for row in events], ["Granted", "Revoked"])
        finally:
            conn.close()


    def test_expired_consent_is_marked_and_audited_once(self):
        consent_id = self.grant("patient-a", "doctor-a")
        conn = self.factory()
        try:
            conn.execute(
                "UPDATE patient_professional_consents SET expires_on = ? WHERE consent_id = ?",
                ((date.today() - timedelta(days=1)).isoformat(), consent_id),
            )
            conn.commit()
        finally:
            conn.close()

        records = list_patient_consents("patient-a", self.factory)
        self.assertEqual(records[0]["status"], "Expired")
        conn = self.factory()
        try:
            events = conn.execute(
                "SELECT event_type FROM patient_consent_audit WHERE consent_id = ? ORDER BY rowid",
                (consent_id,),
            ).fetchall()
            self.assertEqual([row["event_type"] for row in events], ["Granted", "Expired"])
        finally:
            conn.close()

        list_patient_consents("patient-a", self.factory)
        conn = self.factory()
        try:
            count = conn.execute(
                "SELECT COUNT(*) FROM patient_consent_audit WHERE consent_id = ? AND event_type = 'Expired'",
                (consent_id,),
            ).fetchone()[0]
            self.assertEqual(count, 1)
        finally:
            conn.close()


    def test_concurrent_expiry_worker_does_not_duplicate_audit_event(self):
        consent_id = self.grant("patient-a", "doctor-a")
        conn = self.factory()
        try:
            conn.execute(
                "UPDATE patient_professional_consents SET expires_on = ? WHERE consent_id = ?",
                ((date.today() - timedelta(days=1)).isoformat(), consent_id),
            )
            conn.commit()
        finally:
            conn.close()

        original_factory = self.factory
        raced = {"done": False}

        class RacingConnection:
            def __init__(self):
                self.conn = original_factory()

            def execute(self, sql, params=()):
                if (
                    not raced["done"]
                    and "SET status = 'Expired'" in sql
                ):
                    raced["done"] = True
                    competing = original_factory()
                    try:
                        competing.execute(
                            """
                            UPDATE patient_professional_consents
                            SET status = 'Expired'
                            WHERE consent_id = ? AND status = 'Active'
                            """,
                            (consent_id,),
                        )
                        competing.execute(
                            """
                            INSERT INTO patient_consent_audit
                                (event_id, consent_id, actor_user_id, event_type)
                            VALUES ('competing-expiry-event', ?, 'patient-a', 'Expired')
                            """,
                            (consent_id,),
                        )
                        competing.commit()
                    finally:
                        competing.close()
                return self.conn.execute(sql, params)

            def commit(self):
                return self.conn.commit()

            def rollback(self):
                return self.conn.rollback()

            def close(self):
                return self.conn.close()

        self.assertEqual(
            list_patient_consents("patient-a", lambda: RacingConnection())[0]["status"],
            "Expired",
        )
        conn = self.factory()
        try:
            count = conn.execute(
                """
                SELECT COUNT(*) FROM patient_consent_audit
                WHERE consent_id = ? AND event_type = 'Expired'
                """,
                (consent_id,),
            ).fetchone()[0]
            self.assertEqual(count, 1)
        finally:
            conn.close()

    def test_failed_grant_audit_rolls_back_consent_creation(self):
        conn = self.factory()
        try:
            conn.execute("""
                CREATE TRIGGER reject_consent_grant_audit
                BEFORE INSERT ON patient_consent_audit
                WHEN NEW.event_type = 'Granted'
                BEGIN
                    SELECT RAISE(ABORT, 'audit unavailable');
                END
            """)
            conn.commit()
        finally:
            conn.close()

        with self.assertRaises(sqlite3.IntegrityError):
            self.grant("patient-a", "doctor-a")

        conn = self.factory()
        try:
            count = conn.execute(
                "SELECT COUNT(*) FROM patient_professional_consents WHERE patient_user_id = 'patient-a'"
            ).fetchone()[0]
            self.assertEqual(count, 0)
        finally:
            conn.close()

    def test_failed_expiry_audit_rolls_back_status_change(self):
        consent_id = self.grant("patient-a", "doctor-a")
        conn = self.factory()
        try:
            conn.execute(
                "UPDATE patient_professional_consents SET expires_on = ? WHERE consent_id = ?",
                ((date.today() - timedelta(days=1)).isoformat(), consent_id),
            )
            conn.execute("""
                CREATE TRIGGER reject_consent_expiry_audit
                BEFORE INSERT ON patient_consent_audit
                WHEN NEW.event_type = 'Expired'
                BEGIN
                    SELECT RAISE(ABORT, 'audit unavailable');
                END
            """)
            conn.commit()
        finally:
            conn.close()

        with self.assertRaises(sqlite3.IntegrityError):
            list_patient_consents("patient-a", self.factory)

        conn = self.factory()
        try:
            status = conn.execute(
                "SELECT status FROM patient_professional_consents WHERE consent_id = ?",
                (consent_id,),
            ).fetchone()["status"]
            self.assertEqual(status, "Active")
            expired_events = conn.execute(
                "SELECT COUNT(*) FROM patient_consent_audit WHERE consent_id = ? AND event_type = 'Expired'",
                (consent_id,),
            ).fetchone()[0]
            self.assertEqual(expired_events, 0)
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()
