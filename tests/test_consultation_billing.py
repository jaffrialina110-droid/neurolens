"""Focused tests for consultation invoice eligibility and idempotency."""
import json
import sqlite3
import unittest
from datetime import date, timedelta

from modules.consultation_billing import (
    create_consultation_invoice,
    init_billing_tables,
)


class ConsultationBillingTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:neurolens_consultation_billing_{id(self)}?mode=memory&cache=shared"
        self.anchor = sqlite3.connect(self.db_uri, uri=True)
        self.anchor.row_factory = sqlite3.Row
        self.anchor.executescript("""
            CREATE TABLE users (
                id TEXT PRIMARY KEY,
                display_name TEXT NOT NULL,
                active INTEGER NOT NULL DEFAULT 1
            );
            CREATE TABLE professional_applications (
                user_id TEXT PRIMARY KEY,
                status TEXT NOT NULL
            );
            CREATE TABLE secure_appointment_requests (
                request_id TEXT PRIMARY KEY,
                patient_user_id TEXT NOT NULL,
                professional_user_id TEXT NOT NULL,
                status TEXT NOT NULL,
                preferred_date TEXT NOT NULL,
                preferred_time TEXT NOT NULL,
                reschedule_status TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE patient_professional_consents (
                consent_id TEXT PRIMARY KEY,
                patient_user_id TEXT NOT NULL,
                professional_user_id TEXT NOT NULL,
                purposes_json TEXT NOT NULL,
                expires_on TEXT NOT NULL,
                status TEXT NOT NULL
            );
            INSERT INTO users(id, display_name, active)
            VALUES ('patient-1', 'Patient One', 1), ('doctor-1', 'Doctor One', 1);
            INSERT INTO professional_applications(user_id, status)
            VALUES ('doctor-1', 'Verified');
            INSERT INTO secure_appointment_requests(
                request_id, patient_user_id, professional_user_id,
                status, preferred_date, preferred_time, reschedule_status
            ) VALUES (
                'appointment-1', 'patient-1', 'doctor-1',
                'Accepted', date('now', '+2 day'), '10:00', ''
            );
            INSERT INTO patient_professional_consents(
                consent_id, patient_user_id, professional_user_id,
                purposes_json, expires_on, status
            ) VALUES (
                'consent-1', 'patient-1', 'doctor-1',
                '["appointment_coordination"]', date('now', '+30 day'), 'Active'
            );
        """)
        self.anchor.commit()
        init_billing_tables(self.factory)
        conn = self.factory()
        try:
            conn.execute("""
                INSERT INTO professional_consultation_pricing(professional_user_id, fee_pkr)
                VALUES ('doctor-1', 2000)
            """)
            conn.commit()
        finally:
            conn.close()

    def tearDown(self):
        self.anchor.close()

    def factory(self):
        conn = sqlite3.connect(self.db_uri, uri=True)
        conn.row_factory = sqlite3.Row
        return conn

    def test_accepted_appointment_with_active_consent_can_be_invoiced_once(self):
        first = create_consultation_invoice('appointment-1', 'patient-1', self.factory)
        second = create_consultation_invoice('appointment-1', 'patient-1', self.factory)
        self.assertEqual(first, second)
        conn = self.factory()
        try:
            count = conn.execute(
                "SELECT COUNT(*) AS n FROM consultation_invoices"
            ).fetchone()["n"]
            self.assertEqual(count, 1)
        finally:
            conn.close()

    def test_pending_reschedule_blocks_invoice_creation(self):
        conn = self.factory()
        try:
            conn.execute("""
                UPDATE secure_appointment_requests
                SET reschedule_status = 'Pending'
                WHERE request_id = 'appointment-1'
            """)
            conn.commit()
        finally:
            conn.close()
        with self.assertRaisesRegex(ValueError, "pending reschedule"):
            create_consultation_invoice('appointment-1', 'patient-1', self.factory)

    def test_missing_appointment_coordination_consent_blocks_invoice(self):
        conn = self.factory()
        try:
            conn.execute("DELETE FROM patient_professional_consents")
            conn.commit()
        finally:
            conn.close()
        with self.assertRaisesRegex(ValueError, "consent"):
            create_consultation_invoice('appointment-1', 'patient-1', self.factory)

    def test_unverified_professional_blocks_invoice(self):
        conn = self.factory()
        try:
            conn.execute("""
                UPDATE professional_applications SET status = 'Suspended'
                WHERE user_id = 'doctor-1'
            """)
            conn.commit()
        finally:
            conn.close()
        with self.assertRaisesRegex(ValueError, "not currently eligible"):
            create_consultation_invoice('appointment-1', 'patient-1', self.factory)


if __name__ == "__main__":
    unittest.main()
