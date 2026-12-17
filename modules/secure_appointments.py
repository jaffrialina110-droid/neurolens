"""Consent-gated appointment coordination. No recovery records are exposed."""
from __future__ import annotations
import secrets
import sqlite3
from datetime import date, timedelta
from typing import Any, Callable
import streamlit as st


def _db(factory: Callable[[], Any]):
    return factory()


def init_secure_appointments(factory):
    conn = _db(factory)
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS secure_appointment_requests (
                request_id TEXT PRIMARY KEY,
                patient_user_id TEXT NOT NULL,
                professional_user_id TEXT NOT NULL,
                preferred_date TEXT NOT NULL,
                preferred_time TEXT NOT NULL,
                scheduling_note TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'Pending',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(patient_user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY(professional_user_id) REFERENCES users(id) ON DELETE CASCADE
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_secure_appt_professional ON secure_appointment_requests(professional_user_id, status)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_secure_appt_patient ON secure_appointment_requests(patient_user_id, created_at)")
        conn.commit()
    finally:
        conn.close()


def _active_scope(conn, patient_id, professional_id):
    return bool(conn.execute("""
        SELECT 1
        FROM patient_professional_consents c
        JOIN professional_applications a ON a.user_id = c.professional_user_id
        JOIN users u ON u.id = c.professional_user_id
        WHERE c.patient_user_id = ? AND c.professional_user_id = ?
          AND c.status = 'Active' AND c.expires_on >= ?
          AND a.status = 'Verified' AND u.active = 1
          AND EXISTS (
              SELECT 1 FROM json_each(c.purposes_json)
              WHERE value = 'appointment_coordination'
          )
        LIMIT 1
    """, (patient_id, professional_id, date.today().isoformat())).fetchone())


def _verified_professional(conn, professional_id):
    return bool(conn.execute("""
        SELECT 1 FROM professional_applications a
        JOIN users u ON u.id = a.user_id
        WHERE a.user_id = ? AND a.status = 'Verified' AND u.active = 1
    """, (professional_id,)).fetchone())


def eligible_professionals(patient_id, factory):
    conn = _db(factory)
    try:
        rows = conn.execute("""
            SELECT DISTINCT u.id AS professional_id, a.full_name, a.professional_type
            FROM patient_professional_consents c
            JOIN professional_applications a ON a.user_id = c.professional_user_id
            JOIN users u ON u.id = c.professional_user_id
            WHERE c.patient_user_id = ? AND c.status = 'Active'
              AND c.expires_on >= ? AND a.status = 'Verified' AND u.active = 1
              AND EXISTS (
                  SELECT 1 FROM json_each(c.purposes_json)
                  WHERE value = 'appointment_coordination'
              )
            ORDER BY a.full_name COLLATE NOCASE
        """, (patient_id, date.today().isoformat())).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def create_request(patient_id, professional_id, preferred_date, preferred_time, note, factory):
    if not patient_id or not professional_id or patient_id == professional_id:
        raise ValueError("Choose a valid professional.")
    if preferred_date < date.today() or preferred_date > date.today() + timedelta(days=90):
        raise ValueError("Choose a date within the next 90 days.")
    if preferred_time not in {"Flexible", "Morning", "Afternoon", "Evening"}:
        raise ValueError("Choose a valid time preference.")
    note = (note or "").strip()
    if len(note) > 300:
        raise ValueError("The scheduling note must be 300 characters or fewer.")
    conn = _db(factory)
    request_id = secrets.token_urlsafe(18)
    try:
        if not _active_scope(conn, patient_id, professional_id):
            raise ValueError("Active appointment-coordination consent is required.")
        conn.execute("""
            INSERT INTO secure_appointment_requests
            (request_id, patient_user_id, professional_user_id, preferred_date, preferred_time, scheduling_note)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (request_id, patient_id, professional_id, preferred_date.isoformat(), preferred_time, note))
        conn.commit()
        return request_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _patient_requests(patient_id, factory):
    conn = _db(factory)
    try:
        rows = conn.execute("""
            SELECT r.request_id, r.preferred_date, r.preferred_time, r.scheduling_note,
                   r.status, a.full_name AS professional_name, a.professional_type
            FROM secure_appointment_requests r
            JOIN professional_applications a ON a.user_id = r.professional_user_id
            WHERE r.patient_user_id = ? ORDER BY r.created_at DESC
        """, (patient_id,)).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def _professional_requests(professional_id, factory):
    conn = _db(factory)
    try:
        rows = conn.execute("""
            SELECT r.request_id, r.preferred_date, r.preferred_time, r.scheduling_note,
                   r.status, u.display_name AS patient_name
            FROM secure_appointment_requests r
            JOIN users u ON u.id = r.patient_user_id
            WHERE r.professional_user_id = ? ORDER BY r.created_at DESC
        """, (professional_id,)).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def respond_request(request_id, professional_id, status, factory):
    if status not in {"Accepted", "Declined"}:
        raise ValueError("Invalid response.")
    conn = _db(factory)
    try:
        row = conn.execute("""
            SELECT patient_user_id FROM secure_appointment_requests
            WHERE request_id = ? AND professional_user_id = ? AND status = 'Pending'
        """, (request_id, professional_id)).fetchone()
        if not row:
            return False
        if not _verified_professional(conn, professional_id):
            raise ValueError("A verified, active professional account is required.")
        if not _active_scope(conn, row["patient_user_id"], professional_id):
            raise ValueError("The appointment-coordination consent is no longer active.")
        cur = conn.execute("""
            UPDATE secure_appointment_requests
            SET status = ?, updated_at = CURRENT_TIMESTAMP
            WHERE request_id = ? AND professional_user_id = ? AND status = 'Pending'
        """, (status, request_id, professional_id))
        conn.commit()
        return cur.rowcount == 1
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def cancel_request(request_id, patient_id, factory):
    conn = _db(factory)
    try:
        cur = conn.execute("""
            UPDATE secure_appointment_requests
            SET status = 'Cancelled', updated_at = CURRENT_TIMESTAMP
            WHERE request_id = ? AND patient_user_id = ? AND status = 'Pending'
        """, (request_id, patient_id))
        conn.commit()
        return cur.rowcount == 1
    finally:
        conn.close()


def render_secure_appointment_requests(user, factory):
    user_id = str(user.get("id", "")) if user else ""
    if not user_id:
        st.info("Please sign in first.")
        return
    init_secure_appointments(factory)
    st.title("Secure Appointment Requests")
    st.caption("Scheduling only. Do not enter medical details or emergency information.")
    st.warning("Requests require an active appointment-coordination consent and a verified professional. This is not an emergency service.")

    professionals = eligible_professionals(user_id, factory)
    if professionals:
        labels = {f"{p['full_name']} · {p['professional_type']}": p["professional_id"] for p in professionals}
        with st.form("secure_appointment_request_form"):
            chosen = st.selectbox("Professional", list(labels))
            when = st.date_input("Preferred date", value=date.today() + timedelta(days=1), min_value=date.today(), max_value=date.today() + timedelta(days=90))
            time_pref = st.selectbox("Preferred time", ["Flexible", "Morning", "Afternoon", "Evening"])
            note = st.text_area("Short scheduling note (optional; no health details)", max_chars=300)
            sent = st.form_submit_button("Send appointment request")
        if sent:
            try:
                ref = create_request(user_id, labels[chosen], when, time_pref, note, factory)
                st.success("Appointment request sent.")
                st.caption("Reference: " + ref)
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))
            except sqlite3.Error:
                st.error("The request could not be saved. Please try again.")
    else:
        st.info("No professional has an active appointment-coordination consent from you. Grant that specific consent in Patient Consent Centre first.")

    st.subheader("My requests")
    for item in _patient_requests(user_id, factory):
        with st.container(border=True):
            st.write("**" + item["professional_name"] + " · " + item["professional_type"] + "**")
            st.write(item["preferred_date"] + " · " + item["preferred_time"] + " · " + item["status"])
            if item["scheduling_note"]:
                st.caption(item["scheduling_note"])
            if item["status"] == "Pending" and st.button("Cancel request", key="cancel_appt_" + item["request_id"]):
                if cancel_request(item["request_id"], user_id, factory):
                    st.success("Request cancelled.")
                    st.rerun()

    conn = _db(factory)
    try:
        verified = _verified_professional(conn, user_id)
    finally:
        conn.close()
    if verified:
        st.divider()
        st.subheader("Requests received by your professional account")
        for item in _professional_requests(user_id, factory):
            with st.container(border=True):
                st.write("**" + item["patient_name"] + "**")
                st.write(item["preferred_date"] + " · " + item["preferred_time"] + " · " + item["status"])
                if item["scheduling_note"]:
                    st.caption(item["scheduling_note"])
                if item["status"] == "Pending":
                    left, right = st.columns(2)
                    with left:
                        if st.button("Accept", key="accept_appt_" + item["request_id"]):
                            try:
                                if respond_request(item["request_id"], user_id, "Accepted", factory):
                                    st.success("Request accepted.")
                                    st.rerun()
                            except ValueError as exc:
                                st.error(str(exc))
                    with right:
                        if st.button("Decline", key="decline_appt_" + item["request_id"]):
                            try:
                                if respond_request(item["request_id"], user_id, "Declined", factory):
                                    st.info("Request declined.")
                                    st.rerun()
                            except ValueError as exc:
                                st.error(str(exc))
