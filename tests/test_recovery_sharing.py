"""Consent-gated Recovery Space read access tests."""
import json
import sqlite3
import unittest
from datetime import date, timedelta

from modules.patient_consent import grant_consent, init_consent_tables, revoke_patient_consent
from modules.recovery_space import init_recovery_tables
from modules.recovery_sharing import get_consent_scoped_recovery_data


class RecoverySharingTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:neurolens_recovery_share_{id(self)}?mode=memory&cache=shared"
        self.anchor = sqlite3.connect(self.db_uri, uri=True)
        self.anchor.row_factory = sqlite3.Row
        self.anchor.executescript("""
            CREATE TABLE users (id TEXT PRIMARY KEY, active INTEGER NOT NULL DEFAULT 1);
            CREATE TABLE professional_applications (
                user_id TEXT PRIMARY KEY, full_name TEXT NOT NULL,
                professional_type TEXT NOT NULL, qualifications TEXT,
                institution TEXT, country TEXT, status TEXT NOT NULL
            );
            INSERT INTO users(id, active) VALUES
                ('patient-a',1), ('patient-b',1), ('doctor-a',1), ('doctor-b',1);
            INSERT INTO professional_applications VALUES
                ('doctor-a','Doctor A','Doctor','MBBS','Clinic A','PK','Verified'),
                ('doctor-b','Doctor B','Doctor','MBBS','Clinic B','PK','Verified');
        """)
        self.anchor.commit()
        init_consent_tables(self.factory)
        init_recovery_tables(self.factory)
        with self.factory() as conn:
            conn.execute("""
                INSERT INTO recovery_checkins
                (user_id,checkin_date,mood,energy,craving_level,sleep_quality,support_preference)
                VALUES ('patient-a',?,'Okay','Moderate',2,'Moderate','No additional support right now')
            """, (date.today().isoformat(),))
            conn.execute("""
                INSERT INTO recovery_checkins
                (user_id,checkin_date,mood,energy,craving_level,sleep_quality,support_preference)
                VALUES ('patient-b',?,'Difficult','Low',8,'Low','I would like professional support')
            """, (date.today().isoformat(),))
            conn.execute("""
                INSERT INTO recovery_goals (user_id,goal_key,status)
                VALUES ('patient-a','Build a steady daily routine','Active')
            """)
        self.consent("patient-a", "doctor-a", ["recovery_summary", "recovery_goals"])

    def tearDown(self):
        self.anchor.close()

    def factory(self):
        conn = sqlite3.connect(self.db_uri, uri=True)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def consent(self, patient, doctor, purposes):
        return grant_consent(
            patient, doctor, purposes, date.today() + timedelta(days=20), self.factory
        )

    def test_exact_professional_and_patient_scope_only(self):
        rows = get_consent_scoped_recovery_data(
            "patient-a", "doctor-a", "recovery_summary", self.factory
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["mood"], "Okay")
        self.assertNotIn("user_id", rows[0])
        self.assertFalse(get_consent_scoped_recovery_data(
            "patient-b", "doctor-a", "recovery_summary", self.factory
        ))
        self.assertFalse(get_consent_scoped_recovery_data(
            "patient-a", "doctor-b", "recovery_summary", self.factory
        ))

    def test_purpose_isolation(self):
        self.assertFalse(get_consent_scoped_recovery_data(
            "patient-a", "doctor-a", "appointment_coordination", self.factory
        ))
        goals = get_consent_scoped_recovery_data(
            "patient-a", "doctor-a", "recovery_goals", self.factory
        )
        self.assertEqual([row["goal_key"] for row in goals], ["Build a steady daily routine"])
        self.assertNotIn("patient-a", json.dumps(goals))

    def test_revocation_blocks_next_read(self):
        consent_id = self.consent("patient-b", "doctor-b", ["recovery_summary"])
        self.assertTrue(get_consent_scoped_recovery_data(
            "patient-b", "doctor-b", "recovery_summary", self.factory
        ))
        self.assertTrue(revoke_patient_consent(consent_id, "patient-b", self.factory))
        self.assertEqual(get_consent_scoped_recovery_data(
            "patient-b", "doctor-b", "recovery_summary", self.factory
        ), [])

    def test_unverified_professional_is_denied(self):
        conn = self.factory()
        try:
            conn.execute("UPDATE professional_applications SET status='Rejected' WHERE user_id='doctor-a'")
            conn.commit()
        finally:
            conn.close()
        self.assertEqual(get_consent_scoped_recovery_data(
            "patient-a", "doctor-a", "recovery_summary", self.factory
        ), [])

    def test_inactive_professional_account_is_denied(self):
        conn = self.factory()
        try:
            conn.execute("UPDATE users SET active = 0 WHERE id = 'doctor-a'")
            conn.commit()
        finally:
            conn.close()
        self.assertEqual(get_consent_scoped_recovery_data(
            "patient-a", "doctor-a", "recovery_summary", self.factory
        ), [])

    def test_missing_and_self_professional_identity_are_denied(self):
        self.assertEqual(get_consent_scoped_recovery_data(
            "patient-a", "", "recovery_summary", self.factory
        ), [])
        self.assertEqual(get_consent_scoped_recovery_data(
            "patient-a", "patient-a", "recovery_summary", self.factory
        ), [])

    def test_expired_consent_is_denied(self):
        self.assertEqual(get_consent_scoped_recovery_data(
            "patient-a", "doctor-a", "recovery_summary", self.factory,
            today=date.today() + timedelta(days=21)
        ), [])


    def test_inactive_patient_cannot_share_existing_consent(self):
        conn = self.factory()
        try:
            conn.execute("UPDATE users SET active = 0 WHERE id = 'patient-a'")
            conn.commit()
        finally:
            conn.close()
        self.assertEqual(
            get_consent_scoped_recovery_data(
                "patient-a", "doctor-a", "recovery_summary", self.factory
            ),
            [],
        )

    def test_consent_expiry_is_valid_on_expiry_date_but_not_after(self):
        consent_id = self.consent("patient-b", "doctor-b", ["recovery_summary"])
        expiry = date.today() + timedelta(days=20)
        conn = self.factory()
        try:
            conn.execute(
                "UPDATE patient_professional_consents SET expires_on = ? WHERE consent_id = ?",
                (expiry.isoformat(), consent_id),
            )
            conn.commit()
        finally:
            conn.close()

        on_expiry = get_consent_scoped_recovery_data(
            "patient-b", "doctor-b", "recovery_summary", self.factory, today=expiry
        )
        after_expiry = get_consent_scoped_recovery_data(
            "patient-b", "doctor-b", "recovery_summary", self.factory,
            today=expiry + timedelta(days=1),
        )
        self.assertEqual(len(on_expiry), 1)
        self.assertEqual(after_expiry, [])

    def test_malformed_consent_purpose_json_fails_closed(self):
        conn = self.factory()
        try:
            conn.execute(
                "UPDATE patient_professional_consents SET purposes_json = ? WHERE patient_user_id = ?",
                ("{invalid-json", "patient-a"),
            )
            conn.commit()
        finally:
            conn.close()
        self.assertEqual(
            get_consent_scoped_recovery_data(
                "patient-a", "doctor-a", "recovery_summary", self.factory
            ),
            [],
        )


if __name__ == "__main__":
    unittest.main()
