"""Consultation pricing and commission ledger prototype.

This module creates quotes only. It does not collect money, store card details,
mark an invoice paid, or initiate professional payouts.
"""
from __future__ import annotations
import secrets
from datetime import date
from typing import Any, Callable
import streamlit as st

DEFAULT_COMMISSION_BPS = 2500
MIN_COMMISSION_BPS = 2000
MAX_COMMISSION_BPS = 3000
MIN_FEE_PKR = 500
MAX_FEE_PKR = 1000000


def _db(factory):
    return factory()


def init_billing_tables(factory):
    conn = _db(factory)
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS professional_consultation_pricing (
                professional_user_id TEXT PRIMARY KEY,
                fee_pkr INTEGER NOT NULL,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(professional_user_id) REFERENCES users(id) ON DELETE CASCADE
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS consultation_invoices (
                invoice_id TEXT PRIMARY KEY,
                appointment_request_id TEXT NOT NULL UNIQUE,
                patient_user_id TEXT NOT NULL,
                professional_user_id TEXT NOT NULL,
                gross_fee_pkr INTEGER NOT NULL,
                commission_bps INTEGER NOT NULL,
                platform_fee_pkr INTEGER NOT NULL,
                professional_share_pkr INTEGER NOT NULL,
                payment_status TEXT NOT NULL DEFAULT 'Awaiting payment',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(patient_user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY(professional_user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY(appointment_request_id) REFERENCES secure_appointment_requests(request_id) ON DELETE CASCADE
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_consultation_invoice_patient ON consultation_invoices(patient_user_id, created_at)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_consultation_invoice_professional ON consultation_invoices(professional_user_id, created_at)")
        conn.commit()
    finally:
        conn.close()


def set_professional_fee(professional_id, fee_pkr, factory):
    fee = int(fee_pkr)
    if fee < MIN_FEE_PKR or fee > MAX_FEE_PKR:
        raise ValueError(f"Fee must be between PKR {MIN_FEE_PKR:,} and PKR {MAX_FEE_PKR:,}.")
    conn = _db(factory)
    try:
        verified = conn.execute("""
            SELECT 1 FROM professional_applications a
            JOIN users u ON u.id = a.user_id
            WHERE a.user_id = ? AND a.status = 'Verified' AND u.active = 1
        """, (professional_id,)).fetchone()
        if not verified:
            raise ValueError("Only verified, active professionals can set consultation fees.")
        conn.execute("""
            INSERT INTO professional_consultation_pricing(professional_user_id, fee_pkr, updated_at)
            VALUES (?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(professional_user_id) DO UPDATE SET
                fee_pkr = excluded.fee_pkr, updated_at = CURRENT_TIMESTAMP
        """, (professional_id, fee))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_professional_fee(professional_id, factory):
    conn = _db(factory)
    try:
        row = conn.execute("""
            SELECT p.fee_pkr FROM professional_consultation_pricing p
            JOIN professional_applications a ON a.user_id = p.professional_user_id
            JOIN users u ON u.id = p.professional_user_id
            WHERE p.professional_user_id = ? AND a.status = 'Verified' AND u.active = 1
        """, (professional_id,)).fetchone()
        return int(row["fee_pkr"]) if row else None
    finally:
        conn.close()


def _commission_bps():
    try:
        value = int(st.secrets.get("CONSULTATION_PLATFORM_COMMISSION_BPS", DEFAULT_COMMISSION_BPS))
    except Exception:
        value = DEFAULT_COMMISSION_BPS
    return max(MIN_COMMISSION_BPS, min(MAX_COMMISSION_BPS, value))


def create_consultation_invoice(request_id, patient_id, factory):
    conn = _db(factory)
    try:
        appointment = conn.execute("""
            SELECT r.patient_user_id, r.professional_user_id, r.status, r.preferred_date,
                   r.reschedule_status, p.fee_pkr, a.status AS professional_status, u.active
            FROM secure_appointment_requests r
            JOIN professional_consultation_pricing p ON p.professional_user_id = r.professional_user_id
            JOIN professional_applications a ON a.user_id = r.professional_user_id
            JOIN users u ON u.id = r.professional_user_id
            WHERE r.request_id = ? AND r.patient_user_id = ?
        """, (request_id, patient_id)).fetchone()
        if not appointment or appointment["status"] != "Accepted":
            raise ValueError("Only an accepted appointment with a published fee can be invoiced.")
        if appointment["reschedule_status"] == "Pending":
            raise ValueError("Resolve the pending reschedule request before creating an invoice.")
        if appointment["professional_status"] != "Verified" or int(appointment["active"]) != 1:
            raise ValueError("This professional account is not currently eligible.")
        if appointment["preferred_date"] < date.today().isoformat():
            raise ValueError("This appointment date has passed.")
        consent = conn.execute("""
            SELECT 1 FROM patient_professional_consents
            WHERE patient_user_id = ? AND professional_user_id = ?
              AND status = 'Active' AND expires_on >= ?
              AND EXISTS (SELECT 1 FROM json_each(purposes_json) WHERE value = 'appointment_coordination')
            LIMIT 1
        """, (patient_id, appointment["professional_user_id"], date.today().isoformat())).fetchone()
        if not consent:
            raise ValueError("Active appointment-coordination consent is required.")
        existing = conn.execute("""
            SELECT invoice_id FROM consultation_invoices WHERE appointment_request_id = ?
        """, (request_id,)).fetchone()
        if existing:
            return existing["invoice_id"]
        gross = int(appointment["fee_pkr"])
        bps = _commission_bps()
        platform_fee = (gross * bps + 5000) // 10000
        professional_share = gross - platform_fee
        invoice_id = secrets.token_urlsafe(18)
        conn.execute("""
            INSERT INTO consultation_invoices (
                invoice_id, appointment_request_id, patient_user_id, professional_user_id,
                gross_fee_pkr, commission_bps, platform_fee_pkr, professional_share_pkr
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (invoice_id, request_id, patient_id, appointment["professional_user_id"],
              gross, bps, platform_fee, professional_share))
        conn.commit()
        return invoice_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _list_invoices(user_id, role, factory):
    column = "patient_user_id" if role == "patient" else "professional_user_id"
    conn = _db(factory)
    try:
        rows = conn.execute(f"""
            SELECT i.invoice_id, i.gross_fee_pkr, i.commission_bps,
                   i.platform_fee_pkr, i.professional_share_pkr,
                   i.payment_status, i.created_at, i.appointment_request_id,
                   u.display_name AS other_party
            FROM consultation_invoices i
            JOIN users u ON u.id = {"i.professional_user_id" if role == "patient" else "i.patient_user_id"}
            WHERE i.{column} = ? ORDER BY i.created_at DESC
        """, (user_id,)).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def render_consultation_billing(user, factory):
    user_id = str(user.get("id", "")) if user else ""
    if not user_id:
        st.info("Please sign in first.")
        return
    init_billing_tables(factory)
    st.title("Consultation Fees & Billing")
    st.warning("Prototype only: invoices are not payment confirmations. No money is collected, and no professional payout is initiated.")

    conn = _db(factory)
    try:
        verified = conn.execute("""
            SELECT 1 FROM professional_applications a
            JOIN users u ON u.id = a.user_id
            WHERE a.user_id = ? AND a.status = 'Verified' AND u.active = 1
        """, (user_id,)).fetchone()
    finally:
        conn.close()

    if verified:
        st.subheader("Your consultation fee")
        current_fee = get_professional_fee(user_id, factory)
        with st.form("professional_consultation_fee_form"):
            fee = st.number_input(
                "Fee per consultation (PKR)",
                min_value=MIN_FEE_PKR,
                max_value=MAX_FEE_PKR,
                value=current_fee or 2000,
                step=500,
            )
            save = st.form_submit_button("Save consultation fee")
        if save:
            try:
                set_professional_fee(user_id, fee, factory)
                st.success("Consultation fee saved.")
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))

    st.subheader("Create invoice for an accepted appointment")
    conn = _db(factory)
    try:
        accepted = conn.execute("""
            SELECT r.request_id, r.preferred_date, r.preferred_time, a.full_name,
                   p.fee_pkr
            FROM secure_appointment_requests r
            JOIN professional_applications a ON a.user_id = r.professional_user_id
            JOIN professional_consultation_pricing p ON p.professional_user_id = r.professional_user_id
            WHERE r.patient_user_id = ? AND r.status = 'Accepted'
            ORDER BY r.preferred_date
        """, (user_id,)).fetchall()
        accepted = [dict(row) for row in accepted]
    finally:
        conn.close()
    if accepted:
        labels = {
            f"{x['full_name']} · {x['preferred_date']} {x['preferred_time']} · PKR {int(x['fee_pkr']):,}": x["request_id"]
            for x in accepted
        }
        chosen = st.selectbox("Accepted appointment", list(labels))
        selected_fee = next(int(x["fee_pkr"]) for x in accepted if x["request_id"] == labels[chosen])
        bps = _commission_bps()
        platform = (selected_fee * bps + 5000) // 10000
        st.write(f"Consultation fee: PKR {selected_fee:,}")
        st.write(f"NeuroLens platform share ({bps / 100:.0f}%): PKR {platform:,}")
        st.write(f"Professional share: PKR {selected_fee - platform:,}")
        if st.button("Generate invoice (payment not collected)"):
            try:
                invoice_id = create_consultation_invoice(labels[chosen], user_id, factory)
                st.success("Invoice record created: " + invoice_id)
            except ValueError as exc:
                st.error(str(exc))
    else:
        st.info("No accepted appointments with a published consultation fee are available.")

    st.subheader("Your invoice records")
    for invoice in _list_invoices(user_id, "professional" if verified else "patient", factory):
        with st.container(border=True):
            st.write("**Invoice · " + invoice["invoice_id"] + "**")
            st.write("Other party: " + str(invoice["other_party"]))
            st.write("Gross fee: PKR " + f"{invoice['gross_fee_pkr']:,}")
            st.write("Platform share: PKR " + f"{invoice['platform_fee_pkr']:,}")
            st.write("Professional share: PKR " + f"{invoice['professional_share_pkr']:,}")
            st.caption("Status: " + invoice["payment_status"] + " · Not a payment receipt")
