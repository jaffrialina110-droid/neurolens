"""Focused tests for account fee-intent and sponsorship request guards."""
import sqlite3
import unittest

from modules.account_billing import (
    _create_fee_intent,
    _request_sponsorship,
    _owner_set_account_fee,
    _owner_review_sponsorship,
    init_account_billing,
)


class AccountBillingTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:neurolens_account_billing_{id(self)}?mode=memory&cache=shared"
        self.anchor = sqlite3.connect(self.db_uri, uri=True)
        self.anchor.row_factory = sqlite3.Row
        self.anchor.executescript("""
            CREATE TABLE users (
                id TEXT PRIMARY KEY,
                active INTEGER NOT NULL DEFAULT 1
            );
            CREATE TABLE professional_applications (
                user_id TEXT PRIMARY KEY
            );
            INSERT INTO users(id, active) VALUES
                ('patient-1', 1), ('professional-1', 1), ('inactive-1', 0);
            INSERT INTO professional_applications(user_id) VALUES ('professional-1');
        """)
        self.anchor.commit()
        init_account_billing(self.factory)
        self.owner = {"id": "owner-1", "email": "owner@example.com"}

    def tearDown(self):
        self.anchor.close()

    def factory(self):
        conn = sqlite3.connect(self.db_uri, uri=True)
        conn.row_factory = sqlite3.Row
        return conn

    def test_fee_intent_is_idempotent_and_stores_validated_amount(self):
        first = _create_fee_intent('patient-1', 'recovery_user', 2500, self.factory)
        second = _create_fee_intent('patient-1', 'recovery_user', 2500, self.factory)
        self.assertEqual(first, second)
        conn = self.factory()
        try:
            row = conn.execute(
                "SELECT amount_pkr FROM account_fee_intents WHERE intent_id = ?",
                (first,),
            ).fetchone()
            self.assertEqual(row["amount_pkr"], 2500)
        finally:
            conn.close()

    def test_pending_sponsorship_request_is_reused(self):
        first = _request_sponsorship(
            "patient-1", "I cannot afford the account fee right now", self.factory
        )
        second = _request_sponsorship(
            "patient-1", "I need temporary financial support", self.factory
        )
        self.assertEqual(first, second)
        conn = self.factory()
        try:
            rows = conn.execute(
                "SELECT request_id, reason_category FROM recovery_sponsorship_requests WHERE user_id = ?",
                ("patient-1",),
            ).fetchall()
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["request_id"], first)
            self.assertEqual(rows[0]["reason_category"], "I cannot afford the account fee right now")
        finally:
            conn.close()

    def test_fee_intent_rejects_amount_outside_configured_bounds(self):
        for amount in (0, -1, 1000001, 2500.5, True):
            with self.subTest(amount=amount):
                with self.assertRaises(ValueError):
                    _create_fee_intent('patient-1', 'recovery_user', amount, self.factory)

    def test_fee_intent_rejects_fractional_decimal_and_noncanonical_strings(self):
        from decimal import Decimal
        for amount in (Decimal("2500.5"), "02500", "2500.5"):
            with self.subTest(amount=amount):
                with self.assertRaises(ValueError):
                    _create_fee_intent("patient-1", "recovery_user", amount, self.factory)

    def test_owner_fee_setting_rejects_fractional_and_boolean_amounts(self):
        for amount in (2500.5, True, "02500"):
            with self.subTest(amount=amount):
                with self.assertRaises(ValueError):
                    _owner_set_account_fee(
                        "recovery_user", amount, self.factory,
                        self.owner, "owner@example.com"
                    )

    def test_inactive_user_cannot_create_fee_intent_or_sponsorship_request(self):
        with self.assertRaisesRegex(ValueError, "active account"):
            _create_fee_intent('inactive-1', 'recovery_user', 2500, self.factory)
        with self.assertRaisesRegex(ValueError, "active account"):
            _request_sponsorship(
                'inactive-1',
                'I cannot afford the account fee right now',
                self.factory,
            )

    def test_professional_fee_intent_requires_an_application(self):
        with self.assertRaisesRegex(ValueError, "professional application"):
            _create_fee_intent('patient-1', 'professional', 5000, self.factory)
        intent = _create_fee_intent('professional-1', 'professional', 5000, self.factory)
        self.assertTrue(intent)


    def test_owner_mutations_require_exact_configured_owner_email(self):
        for bad_user, configured in (
            ({"id": "x", "email": "other@example.com"}, "owner@example.com"),
            (self.owner, ""),
            (None, "owner@example.com"),
        ):
            with self.subTest(bad_user=bad_user, configured=configured):
                with self.assertRaises(PermissionError):
                    _owner_set_account_fee("recovery_user", 3000, self.factory, bad_user, configured)
                with self.assertRaises(PermissionError):
                    _owner_review_sponsorship("missing", "Declined", self.factory, bad_user, configured)

    def test_owner_fee_setting_and_sponsorship_decision_are_audited(self):
        _owner_set_account_fee("recovery_user", 3000, self.factory, self.owner, "owner@example.com")
        request_id = _request_sponsorship("patient-1", "I cannot afford the account fee right now", self.factory)
        self.assertTrue(_owner_review_sponsorship(
            request_id, "Approved for sponsored access review", self.factory,
            self.owner, "owner@example.com"
        ))
        conn = self.factory()
        try:
            fee = conn.execute("SELECT amount_pkr FROM platform_fee_settings WHERE setting_key = 'RECOVERY_ACCOUNT_FEE_PKR'").fetchone()
            audit = conn.execute(
                "SELECT actor_user_id, actor_email, previous_status, new_status FROM sponsorship_review_audit WHERE request_id = ?",
                (request_id,),
            ).fetchone()
            self.assertEqual(fee["amount_pkr"], 3000)
            self.assertEqual(audit["actor_user_id"], "owner-1")
            self.assertEqual(audit["actor_email"], "owner@example.com")
            self.assertEqual(audit["previous_status"], "Pending review")
            self.assertEqual(audit["new_status"], "Approved for sponsored access review")
        finally:
            conn.close()

    def test_non_pending_sponsorship_cannot_be_reviewed_twice(self):
        request_id = _request_sponsorship("patient-1", "I cannot afford the account fee right now", self.factory)
        self.assertTrue(_owner_review_sponsorship(request_id, "Declined", self.factory, self.owner, "owner@example.com"))
        self.assertFalse(_owner_review_sponsorship(request_id, "Approved for sponsored access review", self.factory, self.owner, "owner@example.com"))
        conn = self.factory()
        try:
            count = conn.execute("SELECT COUNT(*) FROM sponsorship_review_audit WHERE request_id = ?", (request_id,)).fetchone()[0]
            self.assertEqual(count, 1)
        finally:
            conn.close()



    def test_both_owner_fee_settings_roll_back_if_second_audit_fails(self):
        from modules.account_billing import _owner_set_account_fees
        conn = self.factory()
        try:
            conn.execute("""
                CREATE TRIGGER fail_professional_fee_audit
                BEFORE INSERT ON account_fee_settings_audit
                WHEN NEW.setting_key = 'PROFESSIONAL_ACCOUNT_FEE_PKR'
                BEGIN SELECT RAISE(ABORT, 'simulated second fee audit failure'); END
            """)
            conn.commit()
        finally:
            conn.close()
        with self.assertRaises(sqlite3.IntegrityError):
            _owner_set_account_fees(3000, 5000, self.factory, self.owner, "owner@example.com")
        conn = self.factory()
        try:
            rows = conn.execute("SELECT setting_key, amount_pkr FROM platform_fee_settings").fetchall()
            audits = conn.execute("SELECT COUNT(*) FROM account_fee_settings_audit").fetchone()[0]
            self.assertEqual(rows, [])
            self.assertEqual(audits, 0)
        finally:
            conn.close()

    def test_sponsorship_audit_failure_rolls_back_review_status(self):
        request_id = _request_sponsorship("patient-1", "I cannot afford the account fee right now", self.factory)
        conn = self.factory()
        try:
            conn.execute("""
                CREATE TRIGGER fail_sponsorship_audit BEFORE INSERT ON sponsorship_review_audit
                BEGIN SELECT RAISE(ABORT, 'simulated sponsorship audit failure'); END
            """)
            conn.commit()
        finally:
            conn.close()
        with self.assertRaises(sqlite3.IntegrityError):
            _owner_review_sponsorship(
                request_id, "Declined", self.factory,
                self.owner, "owner@example.com"
            )
        conn = self.factory()
        try:
            row = conn.execute(
                "SELECT status FROM recovery_sponsorship_requests WHERE request_id = ?",
                (request_id,),
            ).fetchone()
            audits = conn.execute(
                "SELECT COUNT(*) FROM sponsorship_review_audit WHERE request_id = ?",
                (request_id,),
            ).fetchone()[0]
            self.assertEqual(row["status"], "Pending review")
            self.assertEqual(audits, 0)
        finally:
            conn.close()

    def test_sponsorship_review_requires_owner_account_id(self):
        request_id = _request_sponsorship("patient-1", "I cannot afford the account fee right now", self.factory)
        with self.assertRaises(PermissionError):
            _owner_review_sponsorship(
                request_id, "Declined", self.factory,
                {"email": "owner@example.com"}, "owner@example.com"
            )
        conn = self.factory()
        try:
            row = conn.execute(
                "SELECT status FROM recovery_sponsorship_requests WHERE request_id = ?",
                (request_id,),
            ).fetchone()
            self.assertEqual(row["status"], "Pending review")
        finally:
            conn.close()

    def test_owner_fee_changes_record_actor_and_previous_value_atomically(self):
        _owner_set_account_fee("recovery_user", 3000, self.factory, self.owner, "owner@example.com")
        _owner_set_account_fee("recovery_user", 4500, self.factory, self.owner, "owner@example.com")
        conn = self.factory()
        try:
            rows = conn.execute("""
                SELECT actor_user_id, actor_email, previous_amount_pkr, new_amount_pkr
                FROM account_fee_settings_audit
                WHERE setting_key = 'RECOVERY_ACCOUNT_FEE_PKR'
                ORDER BY audit_id
            """).fetchall()
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0]["actor_user_id"], "owner-1")
            self.assertEqual(rows[0]["actor_email"], "owner@example.com")
            self.assertIsNone(rows[0]["previous_amount_pkr"])
            self.assertEqual(rows[0]["new_amount_pkr"], 3000)
            self.assertEqual(rows[1]["previous_amount_pkr"], 3000)
            self.assertEqual(rows[1]["new_amount_pkr"], 4500)
        finally:
            conn.close()

    def test_fee_audit_failure_rolls_back_owner_fee_change(self):
        conn = self.factory()
        try:
            conn.execute("""
                CREATE TRIGGER fail_fee_audit BEFORE INSERT ON account_fee_settings_audit
                BEGIN SELECT RAISE(ABORT, 'simulated audit failure'); END
            """)
            conn.commit()
        finally:
            conn.close()
        with self.assertRaises(sqlite3.IntegrityError):
            _owner_set_account_fee("recovery_user", 3500, self.factory, self.owner, "owner@example.com")
        conn = self.factory()
        try:
            setting = conn.execute(
                "SELECT amount_pkr FROM platform_fee_settings WHERE setting_key = 'RECOVERY_ACCOUNT_FEE_PKR'"
            ).fetchone()
            audits = conn.execute("SELECT COUNT(*) FROM account_fee_settings_audit").fetchone()[0]
            self.assertIsNone(setting)
            self.assertEqual(audits, 0)
        finally:
            conn.close()

    def test_owner_fee_change_requires_owner_account_id(self):
        with self.assertRaises(PermissionError):
            _owner_set_account_fee(
                "recovery_user", 3000, self.factory,
                {"email": "owner@example.com"}, "owner@example.com"
            )

if __name__ == "__main__":
    unittest.main()
