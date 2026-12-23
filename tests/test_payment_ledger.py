"""Focused unit tests for the provider-neutral payment ledger.

Run with: python -m unittest discover -s tests -v
These tests use SQLite in-memory storage and never contact a payment provider.
"""
import hashlib
import hmac
import json
import sqlite3
import unittest

from modules.payment_ledger import (
    init_payment_ledger,
    verify_and_process_provider_event,
    _require_payment_owner,
    create_refund_request,
)


class PaymentLedgerTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:neurolens_payment_test_{id(self)}?mode=memory&cache=shared"
        self.anchor = sqlite3.connect(self.db_uri, uri=True)
        self.anchor.row_factory = sqlite3.Row
        self.anchor.execute("""
            CREATE TABLE users (
                id TEXT PRIMARY KEY
            )
        """)
        self.anchor.execute("INSERT INTO users(id) VALUES ('owner-1')")
        self.anchor.execute("""
            CREATE TABLE consultation_invoices (
                invoice_id TEXT PRIMARY KEY,
                patient_user_id TEXT NOT NULL,
                gross_fee_pkr INTEGER NOT NULL,
                payment_status TEXT NOT NULL,
                platform_fee_pkr INTEGER NOT NULL,
                professional_share_pkr INTEGER NOT NULL
            )
        """)
        self.anchor.execute("""
            INSERT INTO consultation_invoices
            VALUES ('invoice-1', 'owner-1', 1000, 'Awaiting payment', 250, 750)
        """)
        self.anchor.execute("""
            CREATE TABLE account_fee_intents (
                intent_id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                amount_pkr INTEGER NOT NULL,
                status TEXT NOT NULL
            )
        """)
        self.anchor.execute(
            "INSERT INTO account_fee_intents VALUES ('fee-intent-1', 'owner-1', 500, 'Cancelled')"
        )
        self.anchor.commit()
        init_payment_ledger(self.factory)

    def tearDown(self):
        self.anchor.close()

    def test_refund_registry_migration_is_idempotent_and_references_transactions(self):
        # Re-running initialization simulates an application restart or upgrade.
        init_payment_ledger(self.factory)
        conn = self.factory()
        try:
            foreign_keys = conn.execute(
                "PRAGMA foreign_key_list(processed_provider_refunds)"
            ).fetchall()
            self.assertTrue(any(
                row["table"] == "payment_transactions"
                and row["from"] == "transaction_id"
                and row["to"] == "transaction_id"
                for row in foreign_keys
            ))
            columns = {
                row["name"]: row
                for row in conn.execute(
                    "PRAGMA table_info(processed_provider_refunds)"
                ).fetchall()
            }
            self.assertIn("refund_reference", columns)
            self.assertIn("original_payment_reference", columns)
            self.assertIn("transaction_id", columns)
            self.assertIn("event_id", columns)
            self.assertEqual(
                conn.execute(
                    "SELECT COUNT(*) FROM sqlite_master "
                    "WHERE type='table' AND name='processed_provider_refunds'"
                ).fetchone()[0],
                1,
            )
        finally:
            conn.close()

    def factory(self):
        conn = sqlite3.connect(self.db_uri, uri=True)
        conn.row_factory = sqlite3.Row
        return conn

    def signed_event(self, event):
        payload = json.dumps(event, separators=(",", ":")).encode("utf-8")
        signature = hmac.new(b"test-secret", payload, hashlib.sha256).hexdigest()
        return payload, signature

    def event(self, event_id, event_type, amount=1000, provider_reference="provider-ref",
              original_payment_reference=None):
        event = {
            "event_id": event_id,
            "event_type": event_type,
            "object_type": "consultation_invoice",
            "object_id": "invoice-1",
            "provider_reference": provider_reference,
            "amount_pkr": amount,
            "currency": "PKR",
        }
        if original_payment_reference is not None:
            event["original_payment_reference"] = original_payment_reference
        return event



    def test_refund_request_is_reused_for_same_paid_item(self):
        conn = self.factory()
        try:
            conn.execute("""
                UPDATE consultation_invoices SET payment_status = 'Paid'
                WHERE invoice_id = 'invoice-1'
            """)
            conn.commit()
        finally:
            conn.close()
        first = create_refund_request(
            "owner-1", "consultation_invoice", "invoice-1",
            "Other billing concern", self.factory
        )
        second = create_refund_request(
            "owner-1", "consultation_invoice", "invoice-1",
            "Duplicate payment", self.factory
        )
        self.assertEqual(first, second)
        conn = self.factory()
        try:
            self.assertEqual(conn.execute(
                "SELECT COUNT(*) FROM payment_refund_requests "
                "WHERE object_type='consultation_invoice' AND object_id='invoice-1' "
                "AND user_id='owner-1' AND status='Pending review'"
            ).fetchone()[0], 1)
        finally:
            conn.close()

    def test_refund_review_requires_configured_owner_identity(self):
        _require_payment_owner({"email": "owner@example.com"}, "OWNER@example.com")
        for user, owner_email in (
            ({"email": "other@example.com"}, "owner@example.com"),
            ({"email": "owner@example.com"}, ""),
            (None, "owner@example.com"),
        ):
            with self.subTest(user=user, owner_email=owner_email):
                with self.assertRaises(PermissionError):
                    _require_payment_owner(user, owner_email)

    def _create_pending_refund_request(self, request_id="refund-request-1"):
        conn = self.factory()
        try:
            conn.execute("""
                INSERT INTO payment_refund_requests(
                    refund_request_id, object_type, object_id, user_id, reason_category
                ) VALUES (?, 'consultation_invoice', 'invoice-1', 'owner-1', 'Other billing concern')
            """, (request_id,))
            conn.commit()
        finally:
            conn.close()
        return request_id

    def test_owner_refund_review_records_actor_and_decision_atomically(self):
        from modules.payment_ledger import _owner_review_refund
        request_id = self._create_pending_refund_request()
        owner = {"id": "owner-1", "email": "owner@example.com"}
        self.assertTrue(_owner_review_refund(
            request_id, "Approved for provider processing",
            self.factory, owner, "owner@example.com"
        ))
        self.assertFalse(_owner_review_refund(
            request_id, "Declined", self.factory, owner, "owner@example.com"
        ))
        conn = self.factory()
        try:
            row = conn.execute("""
                SELECT actor_user_id, actor_email, previous_status, new_status
                FROM payment_refund_review_audit WHERE refund_request_id = ?
            """, (request_id,)).fetchone()
            status = conn.execute("""
                SELECT status FROM payment_refund_requests WHERE refund_request_id = ?
            """, (request_id,)).fetchone()["status"]
            self.assertEqual(row["actor_user_id"], "owner-1")
            self.assertEqual(row["actor_email"], "owner@example.com")
            self.assertEqual(row["previous_status"], "Pending review")
            self.assertEqual(row["new_status"], "Approved for provider processing")
            self.assertEqual(status, "Approved for provider processing")
            self.assertEqual(conn.execute(
                "SELECT COUNT(*) FROM payment_refund_review_audit WHERE refund_request_id = ?",
                (request_id,),
            ).fetchone()[0], 1)
        finally:
            conn.close()

    def test_owner_refund_review_rolls_back_if_audit_insert_fails(self):
        from modules.payment_ledger import _owner_review_refund
        request_id = self._create_pending_refund_request("refund-request-audit-failure")
        conn = self.factory()
        try:
            conn.execute("""
                CREATE TRIGGER reject_refund_review_audit
                BEFORE INSERT ON payment_refund_review_audit
                BEGIN
                    SELECT RAISE(ABORT, 'simulated refund audit failure');
                END
            """)
            conn.commit()
        finally:
            conn.close()
        owner = {"id": "owner-1", "email": "owner@example.com"}
        with self.assertRaisesRegex(sqlite3.IntegrityError, "simulated refund audit failure"):
            _owner_review_refund(
                request_id, "Declined", self.factory, owner, "owner@example.com"
            )
        conn = self.factory()
        try:
            status = conn.execute(
                "SELECT status FROM payment_refund_requests WHERE refund_request_id = ?",
                (request_id,),
            ).fetchone()["status"]
            count = conn.execute(
                "SELECT COUNT(*) FROM payment_refund_review_audit WHERE refund_request_id = ?",
                (request_id,),
            ).fetchone()[0]
            self.assertEqual(status, "Pending review")
            self.assertEqual(count, 0)
        finally:
            conn.close()

    def test_owner_refund_review_requires_owner_account_id(self):
        from modules.payment_ledger import _owner_review_refund
        request_id = self._create_pending_refund_request("refund-request-no-id")
        with self.assertRaises(PermissionError):
            _owner_review_refund(
                request_id, "Declined", self.factory,
                {"email": "owner@example.com"}, "owner@example.com"
            )

    def test_fractional_and_boolean_payment_amounts_are_rejected(self):
        for amount in (1000.5, True, "1000.5", "01000"):
            with self.subTest(amount=amount):
                payload, signature = self.signed_event(
                    self.event("evt-invalid-amount-" + str(amount), "payment.succeeded", amount)
                )
                with self.assertRaises(ValueError):
                    verify_and_process_provider_event(
                        payload, signature, "test-secret", self.factory
                    )
        conn = self.factory()
        try:
            status = conn.execute(
                "SELECT payment_status FROM consultation_invoices WHERE invoice_id='invoice-1'"
            ).fetchone()["payment_status"]
            self.assertEqual(status, "Awaiting payment")
        finally:
            conn.close()

    def test_provider_event_identifiers_must_be_bounded_strings(self):
        invalid_cases = (
            ("event_id", ["not", "an", "id"]),
            ("event_id", "x" * 201),
            ("event_type", 123),
            ("object_type", {"type": "consultation_invoice"}),
            ("object_id", " "),
            ("provider_reference", "ref " ),
            ("provider_reference", "r" * 201),
            ("currency", "PKRR"),
        )
        for index, (field, value) in enumerate(invalid_cases):
            with self.subTest(field=field, value=value):
                event = self.event(f"evt-invalid-identity-{index}", "payment.succeeded")
                event[field] = value
                payload, signature = self.signed_event(event)
                with self.assertRaises(ValueError):
                    verify_and_process_provider_event(
                        payload, signature, "test-secret", self.factory
                    )
        conn = self.factory()
        try:
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM payment_provider_events").fetchone()[0],
                0,
            )
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM payment_transactions").fetchone()[0],
                0,
            )
            status = conn.execute(
                "SELECT payment_status FROM consultation_invoices WHERE invoice_id='invoice-1'"
            ).fetchone()["payment_status"]
            self.assertEqual(status, "Awaiting payment")
        finally:
            conn.close()

    def test_refund_original_reference_must_be_bounded_string(self):
        for index, value in enumerate((["bad"], "x" * 201, " ")):
            with self.subTest(value=value):
                event = self.event(
                    f"evt-invalid-original-ref-{index}", "refund.succeeded",
                    provider_reference="refund-reference",
                    original_payment_reference=value,
                )
                payload, signature = self.signed_event(event)
                with self.assertRaises(ValueError):
                    verify_and_process_provider_event(
                        payload, signature, "test-secret", self.factory
                    )

    def test_provider_event_payload_over_64_kib_is_rejected(self):
        payload = b" " * (65536 + 1)
        signature = hmac.new(b"test-secret", payload, hashlib.sha256).hexdigest()
        with self.assertRaisesRegex(ValueError, "64 KiB limit"):
            verify_and_process_provider_event(
                payload, signature, "test-secret", self.factory
            )
        conn = self.factory()
        try:
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM payment_provider_events").fetchone()[0],
                0,
            )
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM payment_transactions").fetchone()[0],
                0,
            )
        finally:
            conn.close()

    def test_invalid_signature_is_rejected(self):
        payload, _ = self.signed_event(self.event("evt-1", "payment.succeeded"))
        with self.assertRaisesRegex(ValueError, "signature is invalid"):
            verify_and_process_provider_event(payload, "bad-signature", "test-secret", self.factory)

    def test_amount_mismatch_does_not_mark_invoice_paid(self):
        payload, signature = self.signed_event(self.event("evt-2", "payment.succeeded", 999))
        with self.assertRaisesRegex(ValueError, "does not match"):
            verify_and_process_provider_event(payload, signature, "test-secret", self.factory)
        conn = self.factory()
        try:
            status = conn.execute(
                "SELECT payment_status FROM consultation_invoices WHERE invoice_id='invoice-1'"
            ).fetchone()["payment_status"]
            self.assertEqual(status, "Awaiting payment")
        finally:
            conn.close()

    def test_payment_event_rejects_cancelled_account_fee_intent(self):
        event = {
            "event_id": "evt-cancelled-fee-intent",
            "event_type": "payment.succeeded",
            "object_type": "account_fee_intent",
            "object_id": "fee-intent-1",
            "provider_reference": "provider-fee-intent-ref",
            "amount_pkr": 500,
            "currency": "PKR",
        }
        payload, signature = self.signed_event(event)
        with self.assertRaisesRegex(ValueError, "not awaiting payment"):
            verify_and_process_provider_event(
                payload, signature, "test-secret", self.factory
            )
        conn = self.factory()
        try:
            self.assertEqual(
                conn.execute(
                    "SELECT status FROM account_fee_intents WHERE intent_id='fee-intent-1'"
                ).fetchone()["status"],
                "Cancelled",
            )
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM payment_transactions").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM payment_ledger_entries").fetchone()[0], 0)
        finally:
            conn.close()

    def test_payment_event_rejects_invoice_not_awaiting_payment(self):
        conn = self.factory()
        try:
            conn.execute(
                "UPDATE consultation_invoices SET payment_status = 'Cancelled' "
                "WHERE invoice_id = 'invoice-1'"
            )
            conn.commit()
        finally:
            conn.close()
        payload, signature = self.signed_event(
            self.event("evt-cancelled-invoice", "payment.succeeded")
        )
        with self.assertRaisesRegex(ValueError, "not awaiting payment"):
            verify_and_process_provider_event(
                payload, signature, "test-secret", self.factory
            )
        conn = self.factory()
        try:
            status = conn.execute(
                "SELECT payment_status FROM consultation_invoices WHERE invoice_id='invoice-1'"
            ).fetchone()["payment_status"]
            self.assertEqual(status, "Cancelled")
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM payment_transactions").fetchone()[0], 0
            )
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM payment_ledger_entries").fetchone()[0], 0
            )
        finally:
            conn.close()

    def test_signed_payment_is_idempotent_and_records_split(self):
        payload, signature = self.signed_event(self.event("evt-3", "payment.succeeded"))
        first = verify_and_process_provider_event(payload, signature, "test-secret", self.factory)
        second = verify_and_process_provider_event(payload, signature, "test-secret", self.factory)
        self.assertEqual(first["status"], "processed")
        self.assertEqual(second["status"], "duplicate")
        conn = self.factory()
        try:
            status = conn.execute(
                "SELECT payment_status FROM consultation_invoices WHERE invoice_id='invoice-1'"
            ).fetchone()["payment_status"]
            entries = {
                row["entry_type"]: row["amount_pkr"]
                for row in conn.execute("SELECT entry_type, amount_pkr FROM payment_ledger_entries")
            }
            self.assertEqual(status, "Paid")
            self.assertEqual(entries["payment_received"], 1000)
            self.assertEqual(entries["platform_commission"], 250)
            self.assertEqual(entries["professional_payable"], 750)
        finally:
            conn.close()


    def test_refund_must_match_original_payment_reference(self):
        payment_payload, payment_sig = self.signed_event(
            self.event("evt-payment-ref-check", "payment.succeeded")
        )
        verify_and_process_provider_event(payment_payload, payment_sig, "test-secret", self.factory)
        refund_payload, refund_sig = self.signed_event(
            self.event("evt-refund-wrong-reference", "refund.succeeded",
                       provider_reference="refund-ref", original_payment_reference="other-charge")
        )
        with self.assertRaisesRegex(ValueError, "No paid transaction exists"):
            verify_and_process_provider_event(refund_payload, refund_sig, "test-secret", self.factory)
        conn = self.factory()
        try:
            status = conn.execute(
                "SELECT payment_status FROM consultation_invoices WHERE invoice_id='invoice-1'"
            ).fetchone()["payment_status"]
            self.assertEqual(status, "Paid")
        finally:
            conn.close()

    def test_duplicate_refund_reference_with_new_event_id_is_rejected(self):
        payment_payload, payment_sig = self.signed_event(
            self.event("evt-pay-dup-ref", "payment.succeeded")
        )
        verify_and_process_provider_event(payment_payload, payment_sig, "test-secret", self.factory)
        refund = self.event(
            "evt-refund-dup-one", "refund.succeeded",
            provider_reference="same-refund-reference",
            original_payment_reference="provider-ref",
        )
        payload, signature = self.signed_event(refund)
        self.assertEqual(
            verify_and_process_provider_event(payload, signature, "test-secret", self.factory)["status"],
            "processed",
        )
        retry = dict(refund, event_id="evt-refund-dup-two")
        payload, signature = self.signed_event(retry)
        with self.assertRaisesRegex(ValueError, "refund reference has already been processed"):
            verify_and_process_provider_event(payload, signature, "test-secret", self.factory)
        conn = self.factory()
        try:
            count = conn.execute(
                "SELECT COUNT(*) FROM payment_ledger_entries WHERE entry_type = 'refund_paid'"
            ).fetchone()[0]
            self.assertEqual(count, 1)
        finally:
            conn.close()

    def test_different_refund_reference_cannot_refund_same_payment_twice(self):
        payment_payload, payment_sig = self.signed_event(
            self.event("evt-pay-one-refund", "payment.succeeded")
        )
        verify_and_process_provider_event(payment_payload, payment_sig, "test-secret", self.factory)
        first = self.event(
            "evt-refund-one", "refund.succeeded",
            provider_reference="refund-reference-one",
            original_payment_reference="provider-ref",
        )
        payload, signature = self.signed_event(first)
        verify_and_process_provider_event(payload, signature, "test-secret", self.factory)
        second = dict(
            first, event_id="evt-refund-two",
            provider_reference="refund-reference-two",
        )
        payload, signature = self.signed_event(second)
        with self.assertRaisesRegex(ValueError, "full refund has already been recorded"):
            verify_and_process_provider_event(payload, signature, "test-secret", self.factory)
        conn = self.factory()
        try:
            count = conn.execute(
                "SELECT COUNT(*) FROM payment_ledger_entries WHERE entry_type = 'refund_paid'"
            ).fetchone()[0]
            self.assertEqual(count, 1)
        finally:
            conn.close()

    def test_payment_processing_rolls_back_all_writes_on_ledger_failure(self):
        conn = self.factory()
        try:
            conn.execute("""
                CREATE TRIGGER reject_payment_ledger_insert
                BEFORE INSERT ON payment_ledger_entries
                BEGIN
                    SELECT RAISE(ABORT, 'simulated ledger write failure');
                END
            """)
            conn.commit()
        finally:
            conn.close()

        payload, signature = self.signed_event(
            self.event("evt-atomic-payment", "payment.succeeded")
        )
        with self.assertRaisesRegex(sqlite3.IntegrityError, "simulated ledger write failure"):
            verify_and_process_provider_event(payload, signature, "test-secret", self.factory)

        conn = self.factory()
        try:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM payment_transactions").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM payment_provider_events").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM payment_ledger_entries").fetchone()[0], 0)
            status = conn.execute(
                "SELECT payment_status FROM consultation_invoices WHERE invoice_id='invoice-1'"
            ).fetchone()["payment_status"]
            self.assertEqual(status, "Awaiting payment")
        finally:
            conn.close()

    def test_refund_processing_rolls_back_when_refund_registry_write_fails(self):
        payment_payload, payment_sig = self.signed_event(
            self.event("evt-atomic-refund-payment", "payment.succeeded")
        )
        verify_and_process_provider_event(payment_payload, payment_sig, "test-secret", self.factory)

        conn = self.factory()
        try:
            conn.execute("""
                CREATE TRIGGER reject_refund_registry_insert
                BEFORE INSERT ON processed_provider_refunds
                BEGIN
                    SELECT RAISE(ABORT, 'simulated refund registry failure');
                END
            """)
            conn.commit()
        finally:
            conn.close()

        refund_payload, refund_sig = self.signed_event(
            self.event(
                "evt-atomic-refund", "refund.succeeded",
                provider_reference="atomic-refund-reference",
                original_payment_reference="provider-ref",
            )
        )
        with self.assertRaisesRegex(sqlite3.IntegrityError, "simulated refund registry failure"):
            verify_and_process_provider_event(
                refund_payload, refund_sig, "test-secret", self.factory
            )

        conn = self.factory()
        try:
            status = conn.execute(
                "SELECT payment_status FROM consultation_invoices WHERE invoice_id='invoice-1'"
            ).fetchone()["payment_status"]
            tx_status = conn.execute(
                "SELECT status FROM payment_transactions WHERE provider_reference='provider-ref'"
            ).fetchone()["status"]
            self.assertEqual(status, "Paid")
            self.assertEqual(tx_status, "Paid")
            self.assertEqual(conn.execute(
                "SELECT COUNT(*) FROM payment_ledger_entries WHERE entry_type LIKE 'refund%'"
            ).fetchone()[0], 0)
            self.assertEqual(conn.execute(
                "SELECT COUNT(*) FROM processed_provider_refunds"
            ).fetchone()[0], 0)
            self.assertEqual(conn.execute(
                "SELECT COUNT(*) FROM payment_provider_events WHERE event_id='evt-atomic-refund'"
            ).fetchone()[0], 0)
        finally:
            conn.close()

    def test_refund_without_original_payment_reference_is_rejected(self):
        payload, signature = self.signed_event(
            self.event("evt-refund-no-reference", "refund.succeeded", provider_reference="refund-ref")
        )
        with self.assertRaisesRegex(ValueError, "original_payment_reference"):
            verify_and_process_provider_event(payload, signature, "test-secret", self.factory)

    def test_provider_refund_closes_pending_review_request_and_audits_it(self):
        payment_payload, payment_sig = self.signed_event(
            self.event("evt-payment-pending-review", "payment.succeeded")
        )
        verify_and_process_provider_event(payment_payload, payment_sig, "test-secret", self.factory)
        request_id = create_refund_request(
            "owner-1", "consultation_invoice", "invoice-1",
            "Other billing concern", self.factory
        )
        refund_payload, refund_sig = self.signed_event(
            self.event(
                "evt-refund-closes-request", "refund.succeeded",
                provider_reference="refund-closes-request",
                original_payment_reference="provider-ref",
            )
        )
        verify_and_process_provider_event(
            refund_payload, refund_sig, "test-secret", self.factory
        )
        conn = self.factory()
        try:
            request = conn.execute(
                "SELECT status FROM payment_refund_requests WHERE refund_request_id = ?",
                (request_id,),
            ).fetchone()
            audit = conn.execute("""
                SELECT actor_user_id, actor_email, previous_status, new_status
                FROM payment_refund_review_audit WHERE refund_request_id = ?
            """, (request_id,)).fetchone()
            self.assertEqual(request["status"], "Closed - provider refund completed")
            self.assertEqual(audit["actor_user_id"], "system:payment-provider")
            self.assertEqual(audit["actor_email"], "verified-provider-event")
            self.assertEqual(audit["previous_status"], "Pending review")
            self.assertEqual(audit["new_status"], "Closed - provider refund completed")
        finally:
            conn.close()

    def test_provider_refund_rolls_back_if_refund_audit_insert_fails(self):
        payment_payload, payment_sig = self.signed_event(
            self.event("evt-payment-audit-rollback", "payment.succeeded")
        )
        verify_and_process_provider_event(payment_payload, payment_sig, "test-secret", self.factory)
        request_id = create_refund_request(
            "owner-1", "consultation_invoice", "invoice-1",
            "Other billing concern", self.factory
        )
        conn = self.factory()
        try:
            conn.execute("""
                CREATE TRIGGER reject_provider_refund_audit
                BEFORE INSERT ON payment_refund_review_audit
                BEGIN
                    SELECT RAISE(ABORT, 'simulated provider refund audit failure');
                END
            """)
            conn.commit()
        finally:
            conn.close()

        refund_payload, refund_sig = self.signed_event(
            self.event(
                "evt-refund-audit-rollback", "refund.succeeded",
                provider_reference="refund-audit-rollback",
                original_payment_reference="provider-ref",
            )
        )
        with self.assertRaisesRegex(
            sqlite3.IntegrityError, "simulated provider refund audit failure"
        ):
            verify_and_process_provider_event(
                refund_payload, refund_sig, "test-secret", self.factory
            )

        conn = self.factory()
        try:
            invoice_status = conn.execute(
                "SELECT payment_status FROM consultation_invoices WHERE invoice_id='invoice-1'"
            ).fetchone()["payment_status"]
            transaction_status = conn.execute(
                "SELECT status FROM payment_transactions WHERE provider_reference='provider-ref'"
            ).fetchone()["status"]
            request_status = conn.execute(
                "SELECT status FROM payment_refund_requests WHERE refund_request_id=?",
                (request_id,),
            ).fetchone()["status"]
            self.assertEqual(invoice_status, "Paid")
            self.assertEqual(transaction_status, "Paid")
            self.assertEqual(request_status, "Pending review")
            self.assertEqual(conn.execute(
                "SELECT COUNT(*) FROM payment_ledger_entries WHERE entry_type LIKE 'refund%'"
            ).fetchone()[0], 0)
            self.assertEqual(conn.execute(
                "SELECT COUNT(*) FROM processed_provider_refunds"
            ).fetchone()[0], 0)
            self.assertEqual(conn.execute(
                "SELECT COUNT(*) FROM payment_provider_events WHERE event_id='evt-refund-audit-rollback'"
            ).fetchone()[0], 0)
        finally:
            conn.close()

    def test_provider_refund_closes_approved_review_request(self):
        from modules.payment_ledger import _owner_review_refund
        payment_payload, payment_sig = self.signed_event(
            self.event("evt-payment-approved-review", "payment.succeeded")
        )
        verify_and_process_provider_event(payment_payload, payment_sig, "test-secret", self.factory)
        request_id = create_refund_request(
            "owner-1", "consultation_invoice", "invoice-1",
            "Other billing concern", self.factory
        )
        owner = {"id": "owner-1", "email": "owner@example.com"}
        self.assertTrue(_owner_review_refund(
            request_id, "Approved for provider processing",
            self.factory, owner, "owner@example.com"
        ))
        refund_payload, refund_sig = self.signed_event(
            self.event(
                "evt-refund-approved-review", "refund.succeeded",
                provider_reference="refund-approved-review",
                original_payment_reference="provider-ref",
            )
        )
        verify_and_process_provider_event(
            refund_payload, refund_sig, "test-secret", self.factory
        )
        conn = self.factory()
        try:
            request = conn.execute(
                "SELECT status FROM payment_refund_requests WHERE refund_request_id=?",
                (request_id,),
            ).fetchone()
            audits = conn.execute("""
                SELECT previous_status, new_status
                FROM payment_refund_review_audit
                WHERE refund_request_id=? ORDER BY reviewed_at, rowid
            """, (request_id,)).fetchall()
            self.assertEqual(request["status"], "Closed - provider refund completed")
            self.assertEqual(len(audits), 2)
            self.assertEqual(audits[0]["previous_status"], "Pending review")
            self.assertEqual(audits[0]["new_status"], "Approved for provider processing")
            self.assertEqual(audits[1]["previous_status"], "Approved for provider processing")
            self.assertEqual(audits[1]["new_status"], "Closed - provider refund completed")
        finally:
            conn.close()

    def test_provider_refund_closes_account_fee_refund_request(self):
        conn = self.factory()
        try:
            conn.execute(
                "UPDATE account_fee_intents SET status='Awaiting payment' WHERE intent_id='fee-intent-1'"
            )
            conn.commit()
        finally:
            conn.close()

        payment_event = {
            "event_id": "evt-account-fee-payment",
            "event_type": "payment.succeeded",
            "object_type": "account_fee_intent",
            "object_id": "fee-intent-1",
            "provider_reference": "account-fee-provider-ref",
            "amount_pkr": 500,
            "currency": "PKR",
        }
        payload, signature = self.signed_event(payment_event)
        verify_and_process_provider_event(payload, signature, "test-secret", self.factory)
        request_id = create_refund_request(
            "owner-1", "account_fee_intent", "fee-intent-1",
            "Other billing concern", self.factory
        )
        refund_event = {
            "event_id": "evt-account-fee-refund",
            "event_type": "refund.succeeded",
            "object_type": "account_fee_intent",
            "object_id": "fee-intent-1",
            "provider_reference": "account-fee-refund-ref",
            "original_payment_reference": "account-fee-provider-ref",
            "amount_pkr": 500,
            "currency": "PKR",
        }
        payload, signature = self.signed_event(refund_event)
        verify_and_process_provider_event(payload, signature, "test-secret", self.factory)

        conn = self.factory()
        try:
            intent_status = conn.execute(
                "SELECT status FROM account_fee_intents WHERE intent_id='fee-intent-1'"
            ).fetchone()["status"]
            request_status = conn.execute(
                "SELECT status FROM payment_refund_requests WHERE refund_request_id=?",
                (request_id,),
            ).fetchone()["status"]
            self.assertEqual(intent_status, "Refunded")
            self.assertEqual(request_status, "Closed - provider refund completed")
            self.assertEqual(conn.execute(
                "SELECT COUNT(*) FROM payment_refund_review_audit WHERE refund_request_id=?",
                (request_id,),
            ).fetchone()[0], 1)
        finally:
            conn.close()

    def test_full_refund_reverses_all_consultation_ledger_entries(self):
        payment_payload, payment_sig = self.signed_event(
            self.event("evt-payment", "payment.succeeded")
        )
        verify_and_process_provider_event(payment_payload, payment_sig, "test-secret", self.factory)

        refund_payload, refund_sig = self.signed_event(
            self.event("evt-refund", "refund.succeeded", provider_reference="refund-ref",
                       original_payment_reference="provider-ref")
        )
        result = verify_and_process_provider_event(
            refund_payload, refund_sig, "test-secret", self.factory
        )
        self.assertEqual(result["status"], "processed")
        conn = self.factory()
        try:
            status = conn.execute(
                "SELECT payment_status FROM consultation_invoices WHERE invoice_id='invoice-1'"
            ).fetchone()["payment_status"]
            net_total = conn.execute(
                "SELECT SUM(amount_pkr) AS total FROM payment_ledger_entries"
            ).fetchone()["total"]
            self.assertEqual(status, "Refunded")
            self.assertEqual(net_total, 0)
        finally:
            conn.close()


    def test_provider_refund_does_not_overwrite_declined_review_request(self):
        from modules.payment_ledger import _owner_review_refund

        payment_payload, payment_sig = self.signed_event(
            self.event("evt-payment-declined-review", "payment.succeeded")
        )
        verify_and_process_provider_event(
            payment_payload, payment_sig, "test-secret", self.factory
        )
        request_id = create_refund_request(
            "owner-1", "consultation_invoice", "invoice-1",
            "Other billing concern", self.factory
        )
        owner = {"id": "owner-1", "email": "owner@example.com"}
        self.assertTrue(_owner_review_refund(
            request_id, "Declined", self.factory, owner, "owner@example.com"
        ))

        refund_payload, refund_sig = self.signed_event(
            self.event(
                "evt-refund-after-decline", "refund.succeeded",
                provider_reference="refund-after-decline",
                original_payment_reference="provider-ref",
            )
        )
        verify_and_process_provider_event(
            refund_payload, refund_sig, "test-secret", self.factory
        )

        conn = self.factory()
        try:
            status = conn.execute(
                "SELECT status FROM payment_refund_requests WHERE refund_request_id=?",
                (request_id,),
            ).fetchone()["status"]
            audits = conn.execute(
                "SELECT previous_status, new_status FROM payment_refund_review_audit "
                "WHERE refund_request_id=? ORDER BY rowid",
                (request_id,),
            ).fetchall()
            self.assertEqual(status, "Declined")
            self.assertEqual(len(audits), 1)
            self.assertEqual(audits[0]["previous_status"], "Pending review")
            self.assertEqual(audits[0]["new_status"], "Declined")
        finally:
            conn.close()


    def test_refund_request_rejects_another_users_consultation_invoice(self):
        conn = self.factory()
        try:
            conn.execute(
                "UPDATE consultation_invoices SET payment_status='Paid' "
                "WHERE invoice_id='invoice-1'"
            )
            conn.commit()
        finally:
            conn.close()

        with self.assertRaisesRegex(
            ValueError, "Only your own paid items"
        ):
            create_refund_request(
                "another-user", "consultation_invoice", "invoice-1",
                "Other billing concern", self.factory
            )

    def test_refund_request_rejects_another_users_account_fee_intent(self):
        conn = self.factory()
        try:
            conn.execute(
                "UPDATE account_fee_intents SET status='Paid' "
                "WHERE intent_id='fee-intent-1'"
            )
            conn.commit()
        finally:
            conn.close()

        with self.assertRaisesRegex(
            ValueError, "Only your own paid items"
        ):
            create_refund_request(
                "another-user", "account_fee_intent", "fee-intent-1",
                "Other billing concern", self.factory
            )


if __name__ == "__main__":
    unittest.main()
