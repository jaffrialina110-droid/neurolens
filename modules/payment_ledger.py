"""Provider-neutral payment ledger primitives.

A signed provider event is required before any record can be marked paid.
This module does not expose an HTTP webhook endpoint or initiate charges,
refunds, transfers, or payouts. Integrate a provider adapter separately.
"""
from __future__ import annotations
import hashlib
import hmac
import json
import secrets
from datetime import datetime, timezone


def init_payment_ledger(factory):
    conn = factory()
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS payment_provider_events (
                event_id TEXT PRIMARY KEY,
                event_type TEXT NOT NULL,
                provider_reference TEXT NOT NULL,
                object_type TEXT NOT NULL,
                object_id TEXT NOT NULL,
                amount_pkr INTEGER NOT NULL,
                currency TEXT NOT NULL DEFAULT 'PKR',
                processed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS payment_transactions (
                transaction_id TEXT PRIMARY KEY,
                object_type TEXT NOT NULL,
                object_id TEXT NOT NULL,
                provider_reference TEXT NOT NULL UNIQUE,
                amount_pkr INTEGER NOT NULL,
                currency TEXT NOT NULL DEFAULT 'PKR',
                status TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS processed_provider_refunds (
                refund_reference TEXT PRIMARY KEY,
                original_payment_reference TEXT NOT NULL UNIQUE,
                transaction_id TEXT NOT NULL,
                event_id TEXT NOT NULL UNIQUE,
                amount_pkr INTEGER NOT NULL,
                processed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(transaction_id) REFERENCES payment_transactions(transaction_id)
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS payment_ledger_entries (
                entry_id TEXT PRIMARY KEY,
                transaction_id TEXT NOT NULL,
                entry_type TEXT NOT NULL,
                amount_pkr INTEGER NOT NULL,
                description TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(transaction_id) REFERENCES payment_transactions(transaction_id)
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS payment_refund_requests (
                refund_request_id TEXT PRIMARY KEY,
                object_type TEXT NOT NULL,
                object_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                reason_category TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Pending review',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                reviewed_at TEXT,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS payment_refund_review_audit (
                audit_id TEXT PRIMARY KEY,
                refund_request_id TEXT NOT NULL,
                actor_user_id TEXT NOT NULL,
                actor_email TEXT NOT NULL,
                previous_status TEXT NOT NULL,
                new_status TEXT NOT NULL,
                reviewed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(refund_request_id) REFERENCES payment_refund_requests(refund_request_id)
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_payment_tx_object ON payment_transactions(object_type, object_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_refund_requests_status ON payment_refund_requests(status, created_at)")
        conn.commit()
    finally:
        conn.close()


def _event_signature(payload: bytes, secret: str) -> str:
    return hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()


def verify_and_process_provider_event(payload: bytes, signature: str, secret: str, factory):
    """Process a minimal provider event only after HMAC verification.

    Expected JSON fields: event_id, event_type, object_type, object_id,
    provider_reference, amount_pkr, currency. The provider adapter must map
    its native verified event into this schema.
    """
    if not secret or not signature or not isinstance(payload, bytes):
        raise ValueError("A configured webhook secret and signature are required.")
    if len(payload) > 65536:
        raise ValueError("Provider event payload exceeds the 64 KiB limit.")
    expected = _event_signature(payload, secret)
    if not hmac.compare_digest(expected, str(signature).strip()):
        raise ValueError("Provider event signature is invalid.")
    try:
        event = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("Provider event payload is invalid.") from exc

    if not isinstance(event, dict):
        raise ValueError("Provider event must be a JSON object.")

    def require_text(field, max_length=200):
        value = event.get(field)
        if (
            not isinstance(value, str)
            or not value.strip()
            or len(value) > max_length
            or value != value.strip()
        ):
            raise ValueError(f"Provider event field '{field}' must be a non-empty, trimmed string of at most {max_length} characters.")
        return value

    # Validate all provider-controlled identifiers before database access.
    require_text("event_id")
    event_type = require_text("event_type", 40)
    object_type = require_text("object_type", 40)
    require_text("object_id")
    require_text("provider_reference")
    currency = require_text("currency", 3)
    if event_type not in ("payment.succeeded", "refund.succeeded"):
        raise ValueError("Unsupported provider event type.")
    if event_type == "refund.succeeded":
        require_text("original_payment_reference")
    if object_type not in ("consultation_invoice", "account_fee_intent"):
        raise ValueError("Unsupported payment object type.")
    if currency.upper() != "PKR":
        raise ValueError("Only PKR payment events are currently supported.")
    raw_amount = event["amount_pkr"]
    if isinstance(raw_amount, bool):
        raise ValueError("Payment amount must be a whole-PKR integer.")
    try:
        amount = int(raw_amount)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("Invalid payment amount.") from exc
    if isinstance(raw_amount, float) and raw_amount != amount:
        raise ValueError("Payment amount must be a whole-PKR integer.")
    if isinstance(raw_amount, str) and raw_amount.strip() != str(amount):
        raise ValueError("Payment amount must be a whole-PKR integer.")
    if amount <= 0:
        raise ValueError("Payment amount must be positive.")

    conn = factory()
    try:
        conn.execute("BEGIN IMMEDIATE")
        if conn.execute("SELECT 1 FROM payment_provider_events WHERE event_id = ?", (str(event["event_id"]),)).fetchone():
            conn.rollback()
            return {"status": "duplicate", "event_id": str(event["event_id"])}

        object_id = str(event["object_id"])
        object_type = str(event["object_type"])
        if object_type == "consultation_invoice":
            target = conn.execute(
                "SELECT gross_fee_pkr, payment_status, platform_fee_pkr, professional_share_pkr FROM consultation_invoices WHERE invoice_id = ?",
                (object_id,),
            ).fetchone()
            target_amount = int(target["gross_fee_pkr"]) if target else None
            target_status = str(target["payment_status"]) if target else None
        else:
            target = conn.execute(
                "SELECT amount_pkr, status FROM account_fee_intents WHERE intent_id = ?",
                (object_id,),
            ).fetchone()
            target_amount = int(target["amount_pkr"]) if target else None
            target_status = str(target["status"]) if target else None
        if target is None:
            raise ValueError("Payment target was not found.")
        if event["event_type"] == "payment.succeeded":
            if amount != target_amount:
                raise ValueError("Provider amount does not match the expected invoice amount.")
            if target_status != "Awaiting payment":
                raise ValueError("Payment target is not awaiting payment.")
            transaction_id = secrets.token_urlsafe(18)
            conn.execute("""
                INSERT INTO payment_transactions(
                    transaction_id, object_type, object_id, provider_reference,
                    amount_pkr, currency, status
                ) VALUES (?, ?, ?, ?, ?, 'PKR', 'Paid')
            """, (transaction_id, object_type, object_id, str(event["provider_reference"]), amount))
            conn.execute("""
                INSERT INTO payment_ledger_entries(transaction_id, entry_type, amount_pkr, description)
                VALUES (?, 'payment_received', ?, 'Verified provider payment')
            """, (transaction_id, amount))
            if object_type == "consultation_invoice":
                conn.execute("""
                    INSERT INTO payment_ledger_entries(transaction_id, entry_type, amount_pkr, description)
                    VALUES (?, 'platform_commission', ?, 'NeuroLens commission accrued; not a payout')
                """, (transaction_id, int(target["platform_fee_pkr"])))
                conn.execute("""
                    INSERT INTO payment_ledger_entries(transaction_id, entry_type, amount_pkr, description)
                    VALUES (?, 'professional_payable', ?, 'Professional share accrued; not a payout')
                """, (transaction_id, int(target["professional_share_pkr"])))
            if object_type == "consultation_invoice":
                conn.execute("UPDATE consultation_invoices SET payment_status = 'Paid' WHERE invoice_id = ?", (object_id,))
            else:
                conn.execute("UPDATE account_fee_intents SET status = 'Paid' WHERE intent_id = ?", (object_id,))
        else:
            if conn.execute(
                "SELECT 1 FROM processed_provider_refunds WHERE refund_reference = ?",
                (str(event["provider_reference"]),),
            ).fetchone():
                raise ValueError("This provider refund reference has already been processed.")
            if conn.execute(
                "SELECT 1 FROM processed_provider_refunds WHERE original_payment_reference = ?",
                (str(event["original_payment_reference"]),),
            ).fetchone():
                raise ValueError("A full refund has already been recorded for this payment.")
            tx = conn.execute("""
                SELECT transaction_id, amount_pkr, status FROM payment_transactions
                WHERE object_type = ? AND object_id = ? AND status = 'Paid'
                  AND provider_reference = ?
                ORDER BY created_at DESC LIMIT 1
            """, (object_type, object_id, str(event["original_payment_reference"]))).fetchone()
            if not tx:
                raise ValueError("No paid transaction exists for this refund event.")
            if amount != int(tx["amount_pkr"]):
                raise ValueError("Only full refunds are supported in this prototype.")
            transaction_id = tx["transaction_id"]
            conn.execute("""
                UPDATE payment_transactions SET status = 'Refunded', updated_at = CURRENT_TIMESTAMP
                WHERE transaction_id = ?
            """, (transaction_id,))
            conn.execute("""
                INSERT INTO payment_ledger_entries(transaction_id, entry_type, amount_pkr, description)
                VALUES (?, 'refund_paid', ?, 'Verified provider refund')
            """, (transaction_id, -amount))
            if object_type == "consultation_invoice":
                invoice = conn.execute("""
                    SELECT platform_fee_pkr, professional_share_pkr
                    FROM consultation_invoices WHERE invoice_id = ?
                """, (object_id,)).fetchone()
                conn.execute("""
                    INSERT INTO payment_ledger_entries(transaction_id, entry_type, amount_pkr, description)
                    VALUES (?, 'platform_commission_reversed', ?, 'Commission reversed after full refund')
                """, (transaction_id, -int(invoice["platform_fee_pkr"])))
                conn.execute("""
                    INSERT INTO payment_ledger_entries(transaction_id, entry_type, amount_pkr, description)
                    VALUES (?, 'professional_payable_reversed', ?, 'Professional payable reversed after full refund')
                """, (transaction_id, -int(invoice["professional_share_pkr"])))
            if object_type == "consultation_invoice":
                conn.execute("UPDATE consultation_invoices SET payment_status = 'Refunded' WHERE invoice_id = ?", (object_id,))
            else:
                conn.execute("UPDATE account_fee_intents SET status = 'Refunded' WHERE intent_id = ?", (object_id,))
            # Close any unresolved refund review request atomically with the verified refund.
            # Approved requests are resolved by provider confirmation; declined requests stay declined.
            pending_requests = conn.execute("""
                SELECT refund_request_id, status
                FROM payment_refund_requests
                WHERE object_type = ? AND object_id = ?
                  AND status IN ('Pending review', 'Approved for provider processing')
            """, (object_type, object_id)).fetchall()
            for request in pending_requests:
                cur = conn.execute("""
                    UPDATE payment_refund_requests
                    SET status = 'Closed - provider refund completed',
                        reviewed_at = CURRENT_TIMESTAMP
                    WHERE refund_request_id = ?
                      AND status IN ('Pending review', 'Approved for provider processing')
                """, (request["refund_request_id"],))
                if cur.rowcount == 1:
                    conn.execute("""
                        INSERT INTO payment_refund_review_audit(
                            audit_id, refund_request_id, actor_user_id, actor_email,
                            previous_status, new_status
                        ) VALUES (?, ?, ?, ?, ?, ?)
                    """, (
                        secrets.token_urlsafe(18), request["refund_request_id"],
                        "system:payment-provider", "verified-provider-event",
                        request["status"], "Closed - provider refund completed",
                    ))

        if event["event_type"] == "refund.succeeded":
            conn.execute("""
                INSERT INTO processed_provider_refunds(
                    refund_reference, original_payment_reference,
                    transaction_id, event_id, amount_pkr
                ) VALUES (?, ?, ?, ?, ?)
            """, (
                str(event["provider_reference"]),
                str(event["original_payment_reference"]),
                transaction_id,
                str(event["event_id"]),
                amount,
            ))
        conn.execute("""
            INSERT INTO payment_provider_events(
                event_id, event_type, provider_reference, object_type, object_id, amount_pkr, currency
            ) VALUES (?, ?, ?, ?, ?, ?, 'PKR')
        """, (str(event["event_id"]), str(event["event_type"]), str(event["provider_reference"]),
              object_type, object_id, amount))
        conn.commit()
        return {"status": "processed", "event_id": str(event["event_id"])}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def create_refund_request(user_id, object_type, object_id, reason_category, factory):
    if object_type not in ("consultation_invoice", "account_fee_intent"):
        raise ValueError("Invalid payment type.")
    allowed_reasons = {
        "Appointment cancelled",
        "Duplicate payment",
        "Service not provided",
        "Other billing concern",
    }
    if reason_category not in allowed_reasons:
        raise ValueError("Choose an available refund reason.")
    conn = factory()
    try:
        conn.execute("BEGIN IMMEDIATE")
        if object_type == "consultation_invoice":
            owned = conn.execute("""
                SELECT 1 FROM consultation_invoices
                WHERE invoice_id = ? AND patient_user_id = ? AND payment_status = 'Paid'
            """, (object_id, user_id)).fetchone()
        else:
            owned = conn.execute("""
                SELECT 1 FROM account_fee_intents
                WHERE intent_id = ? AND user_id = ? AND status = 'Paid'
            """, (object_id, user_id)).fetchone()
        if not owned:
            raise ValueError("Only your own paid items can be submitted for refund review.")
        existing = conn.execute("""
            SELECT refund_request_id FROM payment_refund_requests
            WHERE object_type = ? AND object_id = ? AND user_id = ?
              AND status = 'Pending review'
        """, (object_type, object_id, user_id)).fetchone()
        if existing:
            return existing["refund_request_id"]
        request_id = secrets.token_urlsafe(18)
        conn.execute("""
            INSERT INTO payment_refund_requests(
                refund_request_id, object_type, object_id, user_id, reason_category
            ) VALUES (?, ?, ?, ?, ?)
        """, (request_id, object_type, object_id, user_id, reason_category))
        conn.commit()
        return request_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def render_payment_history(user, factory):
    user_id = str(user.get("id", "")) if user else ""
    if not user_id:
        return
    init_payment_ledger(factory)
    conn = factory()
    try:
        tx = conn.execute("""
            SELECT t.object_type, t.object_id, t.provider_reference, t.amount_pkr,
                   t.status, t.created_at
            FROM payment_transactions t
            WHERE (t.object_type = 'consultation_invoice' AND t.object_id IN
                (SELECT invoice_id FROM consultation_invoices WHERE patient_user_id = ?))
               OR (t.object_type = 'account_fee_intent' AND t.object_id IN
                (SELECT intent_id FROM account_fee_intents WHERE user_id = ?))
            ORDER BY t.created_at DESC LIMIT 50
        """, (user_id, user_id)).fetchall()
        refunds = conn.execute("""
            SELECT refund_request_id, object_type, object_id, reason_category, status, created_at
            FROM payment_refund_requests WHERE user_id = ?
            ORDER BY created_at DESC LIMIT 30
        """, (user_id,)).fetchall()
    finally:
        conn.close()
    st.subheader("Verified payment history")
    if tx:
        st.dataframe([dict(row) for row in tx], use_container_width=True, hide_index=True)
    else:
        st.info("No verified payment transactions yet.")
    st.subheader("Request a refund review")
    paid_items = []
    for row in tx:
        if row["status"] == "Paid":
            paid_items.append(row)
    if paid_items:
        labels = {
            f"{row['object_type']} · {row['object_id']} · PKR {int(row['amount_pkr']):,}": row
            for row in paid_items
        }
        chosen = st.selectbox("Paid item", list(labels), key="refund_paid_item")
        reason = st.selectbox(
            "Reason",
            ["Appointment cancelled", "Duplicate payment", "Service not provided", "Other billing concern"],
            key="refund_reason",
        )
        if st.button("Submit refund review request", key="submit_refund_request"):
            try:
                selected = labels[chosen]
                request_id = create_refund_request(
                    user_id, selected["object_type"], selected["object_id"], reason, factory
                )
                st.success("Refund review request recorded: " + request_id)
            except ValueError as exc:
                st.error(str(exc))
    else:
        st.caption("Only verified paid items can be submitted for refund review.")
    if refunds:
        st.dataframe([dict(row) for row in refunds], use_container_width=True, hide_index=True)



def _require_payment_owner(user, owner_email):
    expected = str(owner_email or "").strip().lower()
    actual = str(user.get("email", "") or "").strip().lower() if isinstance(user, dict) else ""
    if not expected or not actual or actual != expected:
        raise PermissionError("Owner authorization is required.")


def _owner_review_refund(refund_request_id, decision, factory, user, owner_email):
    _require_payment_owner(user, owner_email)
    actor_user_id = str(user.get("id", "") or "").strip() if isinstance(user, dict) else ""
    actor_email = str(user.get("email", "") or "").strip().lower() if isinstance(user, dict) else ""
    if not actor_user_id:
        raise PermissionError("A verified owner account ID is required.")
    allowed = {"Approved for provider processing", "Declined"}
    if decision not in allowed:
        raise ValueError("Invalid refund review outcome.")
    conn = factory()
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("""
            SELECT status FROM payment_refund_requests
            WHERE refund_request_id = ?
        """, (refund_request_id,)).fetchone()
        if not row or row["status"] != "Pending review":
            conn.rollback()
            return False
        cur = conn.execute("""
            UPDATE payment_refund_requests
            SET status = ?, reviewed_at = CURRENT_TIMESTAMP
            WHERE refund_request_id = ? AND status = 'Pending review'
        """, (decision, refund_request_id))
        if cur.rowcount != 1:
            conn.rollback()
            return False
        conn.execute("""
            INSERT INTO payment_refund_review_audit(
                audit_id, refund_request_id, actor_user_id, actor_email,
                previous_status, new_status
            ) VALUES (?, ?, ?, ?, ?, ?)
        """, (
            secrets.token_urlsafe(18), refund_request_id, actor_user_id,
            actor_email, row["status"], decision,
        ))
        conn.commit()
        return True
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def render_owner_payment_review(factory, user, owner_email):
    _require_payment_owner(user, owner_email)
    init_payment_ledger(factory)
    st.subheader("Refund review queue")
    st.caption("Approval means the request may be sent to a payment provider for processing. It does not issue a refund or change the transaction status.")
    conn = factory()
    try:
        rows = conn.execute("""
            SELECT r.refund_request_id, r.object_type, r.object_id,
                   r.reason_category, r.status, r.created_at,
                   u.display_name, u.email
            FROM payment_refund_requests r
            JOIN users u ON u.id = r.user_id
            ORDER BY CASE WHEN r.status = 'Pending review' THEN 0 ELSE 1 END,
                     r.created_at DESC LIMIT 100
        """).fetchall()
        ledger = conn.execute("""
            SELECT entry_type, SUM(amount_pkr) AS total_pkr
            FROM payment_ledger_entries
            GROUP BY entry_type ORDER BY entry_type
        """).fetchall()
    finally:
        conn.close()
    if ledger:
        st.markdown("**Ledger totals by entry type (PKR)**")
        st.dataframe([dict(row) for row in ledger], use_container_width=True, hide_index=True)
    if not rows:
        st.info("No refund requests.")
    for row in rows:
        with st.container(border=True):
            st.write("**" + str(row["display_name"]) + "** · " + str(row["email"]))
            st.write(str(row["object_type"]) + " · " + str(row["object_id"]))
            st.write("Reason: " + str(row["reason_category"]))
            st.caption(str(row["created_at"]) + " · " + str(row["status"]))
            if row["status"] == "Pending review":
                left, right = st.columns(2)
                with left:
                    if st.button("Approve for provider", key="refund_approve_" + row["refund_request_id"]):
                        try:
                            reviewed = _owner_review_refund(row["refund_request_id"], "Approved for provider processing", factory, user, owner_email)
                            if reviewed:
                                st.success("Approved for provider processing. No refund has been issued.")
                            else:
                                st.info("This refund request was already reviewed or is no longer available.")
                            st.rerun()
                        except Exception:
                            st.error("Could not update refund review.")
                with right:
                    if st.button("Decline", key="refund_decline_" + row["refund_request_id"]):
                        try:
                            reviewed = _owner_review_refund(row["refund_request_id"], "Declined", factory, user, owner_email)
                            if reviewed:
                                st.success("Refund request declined.")
                            else:
                                st.info("This refund request was already reviewed or is no longer available.")
                            st.rerun()
                        except Exception:
                            st.error("Could not update refund review.")
