"""Patient-issued, one-use recovery sharing invitation tests."""
import hashlib
import sqlite3
import unittest
from datetime import date, datetime, timedelta, timezone

from modules.patient_consent import grant_consent, init_consent_tables, revoke_patient_consent
from modules.recovery_space import init_recovery_tables
from modules.recovery_share_invites import (
    create_recovery_share_invite, get_granted_recovery_data,
    init_recovery_share_tables, list_professional_recovery_share_grants,
    redeem_recovery_share_invite, list_patient_recovery_share_grants,
    revoke_recovery_share_grant, revoke_recovery_share_invite,
    list_patient_recovery_share_invites, list_patient_recovery_share_audit,
)


class RecoveryShareInviteTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:neurolens_share_invite_{id(self)}?mode=memory&cache=shared"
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
        init_recovery_share_tables(self.factory)
        conn = self.factory()
        try:
            conn.execute("""
                INSERT INTO recovery_checkins
                (user_id,checkin_date,mood,energy,craving_level,sleep_quality,support_preference)
                VALUES (?,?,?,?,?,?,?)
            """, ('patient-a', date.today().isoformat(), 'Okay', 'Moderate', 2, 'Moderate', 'No additional support right now'))
            conn.commit()
        finally:
            conn.close()
        self.consent_id = grant_consent(
            'patient-a', 'doctor-a', ['recovery_summary', 'recovery_goals'],
            date.today() + timedelta(days=10), self.factory
        )
        self.now = datetime(2026, 12, 18, 7, 0, tzinfo=timezone.utc)

    def tearDown(self):
        self.anchor.close()

    def factory(self):
        conn = sqlite3.connect(self.db_uri, uri=True)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def make_invite(self):
        return create_recovery_share_invite(
            'patient-a', self.consent_id, 'recovery_summary', self.factory, now=self.now
        )

    def test_patient_can_create_invite_and_exact_professional_redeems(self):
        token = self.make_invite()
        grant = redeem_recovery_share_invite(token, 'doctor-a', self.factory, now=self.now)
        rows = get_granted_recovery_data(
            grant, 'doctor-a', 'recovery_summary', self.factory, now=self.now
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['mood'], 'Okay')
        self.assertNotIn('patient_user_id', rows[0])
        self.assertEqual(len(list_professional_recovery_share_grants(
            'doctor-a', 'recovery_summary', self.factory, now=self.now
        )), 1)

    def test_invite_token_is_stored_only_as_sha256_hash(self):
        token = self.make_invite()
        conn = self.factory()
        try:
            row = conn.execute(
                "SELECT token_hash FROM recovery_share_invites WHERE patient_user_id = ?",
                ("patient-a",),
            ).fetchone()
            self.assertIsNotNone(row)
            self.assertEqual(row["token_hash"], hashlib.sha256(token.encode("utf-8")).hexdigest())
            self.assertNotEqual(row["token_hash"], token)
        finally:
            conn.close()

    def test_redeem_rejects_non_string_and_oversized_tokens(self):
        for invalid_token in ([], {}, 123, "x" * 257):
            with self.subTest(token_type=type(invalid_token).__name__):
                with self.assertRaises(ValueError):
                    redeem_recovery_share_invite(
                        invalid_token, "doctor-a", self.factory, now=self.now
                    )

    def test_invite_cannot_be_redeemed_at_exact_expiry_time(self):
        token = self.make_invite()
        expiry = self.now + timedelta(hours=24)
        with self.assertRaises(ValueError):
            redeem_recovery_share_invite(token, "doctor-a", self.factory, now=expiry)

    def test_other_professional_cannot_redeem(self):
        token = self.make_invite()
        with self.assertRaises(ValueError):
            redeem_recovery_share_invite(token, 'doctor-b', self.factory, now=self.now)

    def test_invite_is_one_use(self):
        token = self.make_invite()
        redeem_recovery_share_invite(token, 'doctor-a', self.factory, now=self.now)
        with self.assertRaises(ValueError):
            redeem_recovery_share_invite(token, 'doctor-a', self.factory, now=self.now)

    def test_expired_invite_cannot_be_redeemed(self):
        token = self.make_invite()
        later = self.now + timedelta(hours=25)
        with self.assertRaises(ValueError):
            redeem_recovery_share_invite(token, 'doctor-a', self.factory, now=later)

    def test_revoked_consent_blocks_existing_grant(self):
        token = self.make_invite()
        grant = redeem_recovery_share_invite(token, 'doctor-a', self.factory, now=self.now)
        self.assertTrue(revoke_patient_consent(self.consent_id, 'patient-a', self.factory))
        self.assertEqual(get_granted_recovery_data(
            grant, 'doctor-a', 'recovery_summary', self.factory, now=self.now
        ), [])
        self.assertEqual(list_patient_recovery_share_grants(
            'patient-a', self.factory, now=self.now
        ), [])

    def test_existing_grant_denied_when_patient_account_is_inactive(self):
        token = self.make_invite()
        grant = redeem_recovery_share_invite(token, 'doctor-a', self.factory, now=self.now)
        conn = self.factory()
        try:
            conn.execute("UPDATE users SET active = 0 WHERE id = 'patient-a'")
            conn.commit()
        finally:
            conn.close()
        self.assertEqual(get_granted_recovery_data(
            grant, 'doctor-a', 'recovery_summary', self.factory, now=self.now
        ), [])

    def test_existing_grant_denied_when_professional_account_is_inactive(self):
        token = self.make_invite()
        grant = redeem_recovery_share_invite(token, 'doctor-a', self.factory, now=self.now)
        conn = self.factory()
        try:
            conn.execute("UPDATE users SET active = 0 WHERE id = 'doctor-a'")
            conn.commit()
        finally:
            conn.close()
        self.assertEqual(get_granted_recovery_data(
            grant, 'doctor-a', 'recovery_summary', self.factory, now=self.now
        ), [])

    def test_existing_grant_denied_when_professional_is_unverified(self):
        token = self.make_invite()
        grant = redeem_recovery_share_invite(token, 'doctor-a', self.factory, now=self.now)
        conn = self.factory()
        try:
            conn.execute(
                "UPDATE professional_applications SET status = 'Suspended' WHERE user_id = 'doctor-a'"
            )
            conn.commit()
        finally:
            conn.close()
        self.assertEqual(get_granted_recovery_data(
            grant, 'doctor-a', 'recovery_summary', self.factory, now=self.now
        ), [])

    def test_pending_invite_is_hidden_after_consent_revocation(self):
        self.make_invite()
        self.assertEqual(len(list_patient_recovery_share_invites(
            'patient-a', self.factory, now=self.now
        )), 1)
        self.assertTrue(revoke_patient_consent(
            self.consent_id, 'patient-a', self.factory
        ))
        self.assertEqual(list_patient_recovery_share_invites(
            'patient-a', self.factory, now=self.now
        ), [])

    def test_patient_can_revoke_one_share_and_professional_loses_access(self):
        token = self.make_invite()
        grant = redeem_recovery_share_invite(token, 'doctor-a', self.factory, now=self.now)
        self.assertEqual(len(list_patient_recovery_share_grants(
            'patient-a', self.factory, now=self.now
        )), 1)
        self.assertFalse(revoke_recovery_share_grant(
            'patient-b', grant, self.factory, now=self.now
        ))
        self.assertTrue(revoke_recovery_share_grant(
            'patient-a', grant, self.factory, now=self.now
        ))
        self.assertFalse(revoke_recovery_share_grant(
            'patient-a', grant, self.factory, now=self.now
        ))
        self.assertEqual(list_patient_recovery_share_grants(
            'patient-a', self.factory, now=self.now
        ), [])
        self.assertEqual(get_granted_recovery_data(
            grant, 'doctor-a', 'recovery_summary', self.factory, now=self.now
        ), [])
        self.assertEqual(list_professional_recovery_share_grants(
            'doctor-a', 'recovery_summary', self.factory, now=self.now
        ), [])

    def test_share_lifecycle_is_audited_without_token(self):
        token = self.make_invite()
        grant = redeem_recovery_share_invite(token, 'doctor-a', self.factory, now=self.now)
        self.assertTrue(revoke_recovery_share_grant(
            'patient-a', grant, self.factory, now=self.now
        ))
        conn = self.factory()
        try:
            events = conn.execute("""
                SELECT event_type, patient_user_id, professional_user_id, purpose
                FROM recovery_share_audit ORDER BY occurred_at, event_type
            """).fetchall()
            self.assertEqual([row['event_type'] for row in events], [
                'Created', 'Redeemed', 'Revoked'
            ])
            self.assertTrue(all(row['patient_user_id'] == 'patient-a' for row in events))
            self.assertTrue(all(row['professional_user_id'] == 'doctor-a' for row in events))
            columns = [row['name'] for row in conn.execute(
                "PRAGMA table_info(recovery_share_audit)"
            ).fetchall()]
            self.assertNotIn('token', columns)
            self.assertNotIn('token_hash', columns)
        finally:
            conn.close()

    def test_patient_can_cancel_pending_invite(self):
        token = self.make_invite()
        conn = self.factory()
        try:
            invite = conn.execute(
                "SELECT invite_id FROM recovery_share_invites WHERE patient_user_id = ?",
                ('patient-a',)
            ).fetchone()
            invite_id = invite['invite_id']
        finally:
            conn.close()
        self.assertEqual(len(list_patient_recovery_share_invites(
            'patient-a', self.factory, now=self.now
        )), 1)
        self.assertFalse(revoke_recovery_share_invite(
            'patient-b', invite_id, self.factory, now=self.now
        ))
        revoked_at = self.now + timedelta(seconds=1)
        self.assertTrue(revoke_recovery_share_invite(
            'patient-a', invite_id, self.factory, now=revoked_at
        ))
        self.assertFalse(revoke_recovery_share_invite(
            'patient-a', invite_id, self.factory, now=revoked_at
        ))
        with self.assertRaises(ValueError):
            redeem_recovery_share_invite(token, 'doctor-a', self.factory, now=self.now)
        self.assertEqual(list_patient_recovery_share_invites(
            'patient-a', self.factory, now=self.now
        ), [])
        history = list_patient_recovery_share_audit('patient-a', self.factory)
        self.assertEqual([event['event_type'] for event in history], ['Revoked', 'Created'])

    def test_patient_audit_history_is_account_scoped(self):
        self.make_invite()
        self.assertEqual(len(list_patient_recovery_share_audit(
            'patient-a', self.factory
        )), 1)
        self.assertEqual(list_patient_recovery_share_audit(
            'patient-b', self.factory
        ), [])

    def test_audit_history_limit_is_validated(self):
        with self.assertRaises(ValueError):
            list_patient_recovery_share_audit('patient-a', self.factory, limit=0)
        with self.assertRaises(ValueError):
            list_patient_recovery_share_audit('patient-a', self.factory, limit=101)

    def test_professional_share_list_hides_grant_after_consent_revocation(self):
        token = self.make_invite()
        redeem_recovery_share_invite(token, 'doctor-a', self.factory, now=self.now)
        self.assertEqual(len(list_professional_recovery_share_grants(
            'doctor-a', 'recovery_summary', self.factory, now=self.now
        )), 1)
        self.assertTrue(revoke_patient_consent(
            self.consent_id, 'patient-a', self.factory
        ))
        self.assertEqual(list_professional_recovery_share_grants(
            'doctor-a', 'recovery_summary', self.factory, now=self.now
        ), [])

    def test_professional_share_list_hides_grant_after_consent_expiry(self):
        token = self.make_invite()
        redeem_recovery_share_invite(token, 'doctor-a', self.factory, now=self.now)
        conn = self.factory()
        try:
            conn.execute(
                "UPDATE patient_professional_consents SET expires_on = ? WHERE consent_id = ?",
                ((self.now.date() - timedelta(days=1)).isoformat(), self.consent_id)
            )
            conn.commit()
        finally:
            conn.close()
        self.assertEqual(list_professional_recovery_share_grants(
            'doctor-a', 'recovery_summary', self.factory, now=self.now
        ), [])


    def test_patient_share_listing_is_scoped_to_authenticated_patient(self):
        token = self.make_invite()
        grant = redeem_recovery_share_invite(token, 'doctor-a', self.factory, now=self.now)
        self.assertEqual(len(list_patient_recovery_share_grants(
            'patient-a', self.factory, now=self.now
        )), 1)
        self.assertEqual(list_patient_recovery_share_grants(
            'patient-b', self.factory, now=self.now
        ), [])

    def test_professional_share_listing_is_scoped_to_exact_professional(self):
        token = self.make_invite()
        redeem_recovery_share_invite(token, 'doctor-a', self.factory, now=self.now)
        self.assertEqual(len(list_professional_recovery_share_grants(
            'doctor-a', 'recovery_summary', self.factory, now=self.now
        )), 1)
        self.assertEqual(list_professional_recovery_share_grants(
            'doctor-b', 'recovery_summary', self.factory, now=self.now
        ), [])

    def test_grant_data_cannot_be_read_by_another_professional_or_purpose(self):
        token = self.make_invite()
        grant = redeem_recovery_share_invite(token, 'doctor-a', self.factory, now=self.now)
        self.assertEqual(get_granted_recovery_data(
            grant, 'doctor-b', 'recovery_summary', self.factory, now=self.now
        ), [])
        self.assertEqual(get_granted_recovery_data(
            grant, 'doctor-a', 'recovery_goals', self.factory, now=self.now
        ), [])
        self.assertEqual(get_granted_recovery_data(
            grant, 'doctor-a', 'unknown-purpose', self.factory, now=self.now
        ), [])

    def test_wrong_patient_cannot_issue_invite(self):
        with self.assertRaises(ValueError):
            create_recovery_share_invite(
                'doctor-a', self.consent_id, 'recovery_summary', self.factory, now=self.now
            )


    def test_recovery_share_audit_events_are_append_only(self):
        self.make_invite()
        conn = self.factory()
        try:
            event_id = conn.execute(
                "SELECT event_id FROM recovery_share_audit LIMIT 1"
            ).fetchone()["event_id"]
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(
                    "UPDATE recovery_share_audit SET event_type = 'Revoked' WHERE event_id = ?",
                    (event_id,),
                )
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(
                    "DELETE FROM recovery_share_audit WHERE event_id = ?",
                    (event_id,),
                )
        finally:
            conn.close()

    def test_failed_invite_audit_rolls_back_invite_creation(self):
        conn = self.factory()
        try:
            conn.execute("""
                CREATE TRIGGER reject_recovery_invite_created_audit
                BEFORE INSERT ON recovery_share_audit
                WHEN NEW.event_type = 'Created'
                BEGIN
                    SELECT RAISE(ABORT, 'audit unavailable');
                END
            """)
            conn.commit()
        finally:
            conn.close()

        with self.assertRaises(sqlite3.IntegrityError):
            self.make_invite()

        conn = self.factory()
        try:
            invite_count = conn.execute(
                "SELECT COUNT(*) FROM recovery_share_invites"
            ).fetchone()[0]
            audit_count = conn.execute(
                "SELECT COUNT(*) FROM recovery_share_audit"
            ).fetchone()[0]
            self.assertEqual(invite_count, 0)
            self.assertEqual(audit_count, 0)
        finally:
            conn.close()

    def test_failed_redemption_audit_rolls_back_invite_redemption(self):
        token = self.make_invite()
        conn = self.factory()
        try:
            conn.execute("""
                CREATE TRIGGER reject_recovery_invite_redeemed_audit
                BEFORE INSERT ON recovery_share_audit
                WHEN NEW.event_type = 'Redeemed'
                BEGIN
                    SELECT RAISE(ABORT, 'audit unavailable');
                END
            """)
            conn.commit()
        finally:
            conn.close()

        with self.assertRaises(sqlite3.IntegrityError):
            redeem_recovery_share_invite(token, "doctor-a", self.factory, now=self.now)

        conn = self.factory()
        try:
            invite = conn.execute(
                "SELECT redeemed_at FROM recovery_share_invites"
            ).fetchone()
            grants = conn.execute(
                "SELECT COUNT(*) FROM recovery_share_grants"
            ).fetchone()[0]
            self.assertIsNone(invite["redeemed_at"])
            self.assertEqual(grants, 0)
        finally:
            conn.close()


if __name__ == '__main__':
    unittest.main()
