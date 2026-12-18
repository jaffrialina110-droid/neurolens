"""Focused tests for account fee-intent and sponsorship request guards."""
import sqlite3
import unittest

from modules.account_billing import (
    _create_fee_intent,
    _request_sponsorship,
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

    def test_fee_intent_rejects_amount_outside_configured_bounds(self):
        for amount in (0, -1, 1000001, 2500.5, True):
            with self.subTest(amount=amount):
                with self.assertRaises(ValueError):
                    _create_fee_intent('patient-1', 'recovery_user', amount, self.factory)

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


if __name__ == "__main__":
    unittest.main()
