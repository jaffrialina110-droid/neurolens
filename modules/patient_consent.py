"""Patient-controlled consent records for future professional workflows.

This module records explicit, revocable consent only. It does not expose patient
records or authorize data access in any other module.
"""
from __future__ import annotations

import json
import secrets
import sqlite3
from datetime import date, timedelta
from typing import Any, Callable

import streamlit as st


CONSENT_PURPOSES = {
    "recovery_summary": "Discussing a recovery progress summary",
    "recovery_goals": "Discussing goals I choose to share",
    "appointment_coordination": "Coordinating an appointment",
}


def _connect(connection_factory: Callable[[], Any]):
    return connection_factory()


def init_consent_tables(connection_factory: Callable[[], Any]) -> None:
    conn = _connect(connection_factory)
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS patient_professional_consents (
                consent_id TEXT PRIMARY KEY,
                patient_user_id TEXT NOT NULL,
                professional_user_id TEXT NOT NULL,
                purposes_json TEXT NOT NULL,
                granted_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                expires_on TEXT NOT NULL,
                revoked_at TEXT,
                status TEXT NOT NULL DEFAULT 'Active',
                FOREIGN KEY(patient_user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY(professional_user_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_patient_consent_patient
            ON patient_professional_consents(patient_user_id, granted_at)
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_patient_consent_professional
            ON patient_professional_consents(professional_user_id, status, expires_on)
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS patient_consent_audit (
                event_id TEXT PRIMARY KEY,
                consent_id TEXT NOT NULL,
                actor_user_id TEXT NOT NULL,
                event_type TEXT NOT NULL,
                event_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_consent_audit_consent
            ON patient_consent_audit(consent_id, event_at)
            """
        )
        conn.execute(
            """
            CREATE TRIGGER IF NOT EXISTS prevent_patient_consent_audit_update
            BEFORE UPDATE ON patient_consent_audit
            BEGIN
                SELECT RAISE(ABORT, 'Consent audit events are append-only');
            END
            """
        )
        conn.execute(
            """
            CREATE TRIGGER IF NOT EXISTS prevent_patient_consent_audit_delete
            BEFORE DELETE ON patient_consent_audit
            BEGIN
                SELECT RAISE(ABORT, 'Consent audit events are append-only');
            END
            """
        )
        conn.commit()
    finally:
        conn.close()



def is_verified_professional(user_id: str, connection_factory: Callable[[], Any]) -> bool:
    if not user_id:
        return False
    conn = _connect(connection_factory)
    try:
        row = conn.execute(
            """
            SELECT 1
            FROM professional_applications AS a
            JOIN users AS u ON u.id = a.user_id
            WHERE a.user_id = ? AND a.status = 'Verified' AND u.active = 1
            """,
            (user_id,),
        ).fetchone()
        return bool(row)
    finally:
        conn.close()


def has_active_consent(
    patient_user_id: str,
    professional_user_id: str,
    purpose: str,
    connection_factory: Callable[[], Any],
    today: date | None = None,
) -> bool:
    """Check one exact consent scope; this does not fetch or disclose patient data."""
    if (
        not patient_user_id
        or not professional_user_id
        or patient_user_id == professional_user_id
        or purpose not in CONSENT_PURPOSES
    ):
        return False

    conn = _connect(connection_factory)
    try:
        row = conn.execute(
            """
            SELECT c.purposes_json
            FROM patient_professional_consents AS c
            JOIN users AS p ON p.id = c.patient_user_id
            JOIN users AS u ON u.id = c.professional_user_id
            JOIN professional_applications AS a
              ON a.user_id = c.professional_user_id
            WHERE c.patient_user_id = ?
              AND c.professional_user_id = ?
              AND c.status = 'Active'
              AND c.expires_on >= ?
              AND p.active = 1
              AND u.active = 1
              AND a.status = 'Verified'
            ORDER BY c.granted_at DESC
            """,
            (
                patient_user_id,
                professional_user_id,
                (today or date.today()).isoformat(),
            ),
        ).fetchall()
        for item in row:
            try:
                granted_purposes = json.loads(item["purposes_json"])
            except (TypeError, ValueError):
                continue
            if isinstance(granted_purposes, list) and purpose in granted_purposes:
                return True
        return False
    finally:
        conn.close()


def list_verified_professionals(connection_factory: Callable[[], Any]) -> list[dict[str, Any]]:
    conn = _connect(connection_factory)
    try:
        rows = conn.execute(
            """
            SELECT a.user_id, a.full_name, a.professional_type,
                   a.qualifications, a.institution, a.country
            FROM professional_applications AS a
            JOIN users AS u ON u.id = a.user_id
            WHERE a.status = 'Verified' AND u.active = 1
            ORDER BY a.full_name COLLATE NOCASE
            """
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def _write_audit_event(
    conn: Any,
    consent_id: str,
    actor_user_id: str,
    event_type: str,
) -> None:
    conn.execute(
        """
        INSERT INTO patient_consent_audit (
            event_id, consent_id, actor_user_id, event_type
        ) VALUES (?, ?, ?, ?)
        """,
        (secrets.token_urlsafe(16), consent_id, actor_user_id, event_type),
    )


def _expire_due_consents(connection_factory: Callable[[], Any]) -> None:
    conn = _connect(connection_factory)
    try:
        due = conn.execute(
            """
            SELECT consent_id, patient_user_id
            FROM patient_professional_consents
            WHERE status = 'Active' AND expires_on < ?
            """,
            (date.today().isoformat(),),
        ).fetchall()
        for item in due:
            cursor = conn.execute(
                """
                UPDATE patient_professional_consents
                SET status = 'Expired'
                WHERE consent_id = ? AND status = 'Active'
                """,
                (item["consent_id"],),
            )
            # Another expiry worker may have changed the row after our
            # initial SELECT. Audit only the worker that changed Active.
            if cursor.rowcount == 1:
                _write_audit_event(
                    conn, item["consent_id"], item["patient_user_id"], "Expired"
                )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def grant_consent(
    patient_user_id: str,
    professional_user_id: str,
    purposes: list[str],
    expires_on: date,
    connection_factory: Callable[[], Any],
) -> str:
    if not patient_user_id or not professional_user_id:
        raise ValueError("Both accounts are required.")
    if patient_user_id == professional_user_id:
        raise ValueError("You cannot grant consent to your own account.")
    if not purposes or any(item not in CONSENT_PURPOSES for item in purposes):
        raise ValueError("Select at least one valid consent purpose.")
    if expires_on <= date.today() or expires_on > date.today() + timedelta(days=90):
        raise ValueError("Consent expiry must be within the next 90 days.")

    conn = _connect(connection_factory)
    consent_id = secrets.token_urlsafe(18)
    try:
        patient_active = conn.execute(
            "SELECT 1 FROM users WHERE id = ? AND active = 1",
            (patient_user_id,),
        ).fetchone()
        if not patient_active:
            raise ValueError("Consent can only be granted by an active patient account.")

        verified = conn.execute(
            """
            SELECT 1
            FROM professional_applications AS a
            JOIN users AS u ON u.id = a.user_id
            WHERE a.user_id = ? AND a.status = 'Verified' AND u.active = 1
            """,
            (professional_user_id,),
        ).fetchone()
        if not verified:
            raise ValueError("Consent can only be granted to a verified professional.")
        conn.execute(
            """
            INSERT INTO patient_professional_consents (
                consent_id, patient_user_id, professional_user_id,
                purposes_json, expires_on, status
            ) VALUES (?, ?, ?, ?, ?, 'Active')
            """,
            (
                consent_id,
                patient_user_id,
                professional_user_id,
                json.dumps(sorted(set(purposes))),
                expires_on.isoformat(),
            ),
        )
        _write_audit_event(conn, consent_id, patient_user_id, "Granted")
        conn.commit()
        return consent_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def list_patient_consents(
    patient_user_id: str,
    connection_factory: Callable[[], Any],
) -> list[dict[str, Any]]:
    _expire_due_consents(connection_factory)
    conn = _connect(connection_factory)
    try:
        rows = conn.execute(
            """
            SELECT c.consent_id, c.professional_user_id, a.full_name,
                   a.professional_type, c.purposes_json, c.granted_at,
                   c.expires_on, c.revoked_at,
                   CASE
                     WHEN c.status = 'Active'
                      AND (a.status != 'Verified' OR u.active != 1)
                     THEN 'Professional unavailable'
                     ELSE c.status
                   END AS status
            FROM patient_professional_consents AS c
            JOIN professional_applications AS a
              ON a.user_id = c.professional_user_id
            JOIN users AS u ON u.id = c.professional_user_id
            WHERE c.patient_user_id = ?
            ORDER BY c.granted_at DESC
            """,
            (patient_user_id,),
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def list_professional_consents(
    professional_user_id: str,
    connection_factory: Callable[[], Any],
) -> list[dict[str, Any]]:
    _expire_due_consents(connection_factory)
    if not professional_user_id:
        return []
    conn = _connect(connection_factory)
    try:
        rows = conn.execute(
            """
            SELECT c.consent_id, c.purposes_json, c.granted_at,
                   c.expires_on, c.status, c.revoked_at
            FROM patient_professional_consents AS c
            JOIN professional_applications AS a
              ON a.user_id = c.professional_user_id
            JOIN users AS u ON u.id = c.professional_user_id
            WHERE c.professional_user_id = ?
              AND a.status = 'Verified' AND u.active = 1
            ORDER BY c.granted_at DESC
            """,
            (professional_user_id,),
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def revoke_patient_consent(
    consent_id: str,
    patient_user_id: str,
    connection_factory: Callable[[], Any],
) -> bool:
    conn = _connect(connection_factory)
    try:
        cursor = conn.execute(
            """
            UPDATE patient_professional_consents
            SET status = 'Revoked', revoked_at = CURRENT_TIMESTAMP
            WHERE consent_id = ? AND patient_user_id = ? AND status = 'Active'
            """,
            (consent_id, patient_user_id),
        )
        if cursor.rowcount == 1:
            _write_audit_event(conn, consent_id, patient_user_id, "Revoked")
        conn.commit()
        return cursor.rowcount == 1
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()



def list_patient_consent_events(
    consent_id: str,
    patient_user_id: str,
    connection_factory: Callable[[], Any],
) -> list[dict[str, Any]]:
    conn = _connect(connection_factory)
    try:
        rows = conn.execute(
            """
            SELECT e.event_type, e.event_at
            FROM patient_consent_audit AS e
            JOIN patient_professional_consents AS c
              ON c.consent_id = e.consent_id
            WHERE e.consent_id = ? AND c.patient_user_id = ?
            ORDER BY e.event_at ASC
            """,
            (consent_id, patient_user_id),
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def _effective_status(item: dict[str, Any]) -> str:
    if item["status"] == "Professional unavailable":
        return "Professional unavailable"
    if item["status"] == "Revoked":
        return "Revoked"
    if item["expires_on"] < date.today().isoformat():
        return "Expired"
    return item["status"]


def render_patient_consent(user: dict[str, Any], connection_factory: Callable[[], Any]) -> None:
    patient_id = str(user.get("id", "")) if user else ""
    if not patient_id:
        st.info("Please sign in first.")
        return

    init_consent_tables(connection_factory)
    st.title("Patient Consent Centre")
    st.caption("You control which verified professional receives a consent record.")

    st.info(
        "Your consent alone does not reveal records. To share a recovery summary "
        "or selected goals, create a one-use code below and send it only to the "
        "verified professional named in that consent. The code expires within "
        "24 hours; future access still depends on active consent."
    )

    professionals = list_verified_professionals(connection_factory)
    if not professionals:
        st.info("No verified professionals are currently available.")
    else:
        labels = {
            f"{p['full_name']} · {p['professional_type']} · {p['country']}": p
            for p in professionals
        }
        with st.form("patient_consent_grant_form"):
            selected_label = st.selectbox("Choose a verified professional", list(labels))
            purposes = st.multiselect(
                "What are you agreeing to discuss?",
                options=list(CONSENT_PURPOSES),
                format_func=lambda key: CONSENT_PURPOSES[key],
            )
            duration = st.selectbox("Consent duration", [7, 30, 90], format_func=lambda n: f"{n} days")
            confirm = st.checkbox(
                "I understand this records consent for the selected purposes and can be revoked later."
            )
            submit = st.form_submit_button("Record my consent")

        if submit:
            if not confirm:
                st.error("Please confirm that you understand the consent terms.")
            else:
                professional = labels[selected_label]
                try:
                    consent_id = grant_consent(
                        patient_id,
                        professional["user_id"],
                        purposes,
                        date.today() + timedelta(days=int(duration)),
                        connection_factory,
                    )
                    st.success(f"Consent recorded. Reference: {consent_id}")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))
                except sqlite3.Error:
                    st.error("Consent could not be saved. Please try again.")

    st.divider()
    st.subheader("My consent records")
    records = list_patient_consents(patient_id, connection_factory)
    if not records:
        st.caption("You have not granted consent to any professional.")
    for item in records:
        status = _effective_status(item)
        with st.expander(f"{item['full_name']} · {item['professional_type']} · {status}"):
            purposes = json.loads(item["purposes_json"])
            st.write("**Purposes:** " + ", ".join(CONSENT_PURPOSES.get(x, x) for x in purposes))
            st.write(f"**Granted:** {item['granted_at']}")
            st.write(f"**Expires:** {item['expires_on']}")
            with st.expander("Consent activity history"):
                events = list_patient_consent_events(
                    item["consent_id"], patient_id, connection_factory
                )
                if events:
                    for event in events:
                        st.write(f"{event['event_at']} · {event['event_type']}")
                else:
                    st.caption("No activity events available.")
            if status == "Active":
                if st.button("Revoke consent", key=f"revoke_{item['consent_id']}"):
                    try:
                        if revoke_patient_consent(item["consent_id"], patient_id, connection_factory):
                            st.success("Consent revoked.")
                            st.rerun()
                        else:
                            st.info("This consent is no longer active.")
                    except sqlite3.Error:
                        st.error("Consent could not be revoked. Please retry.")


def render_professional_consent_view(user: dict[str, Any], connection_factory: Callable[[], Any]) -> None:
    professional_id = str(user.get("id", "")) if user else ""
    if not professional_id:
        st.info("Please sign in first.")
        return

    init_consent_tables(connection_factory)
    st.subheader("Consent records granted to your professional account")
    st.caption(
        "This view shows consent metadata only. It does not reveal patient identity "
        "or unlock patient records."
    )
    records = list_professional_consents(professional_id, connection_factory)
    if not records:
        st.caption("No patients have granted consent to this account.")
        return

    for item in records:
        status = _effective_status(item)
        with st.container(border=True):
            st.write(f"**Consent reference:** {item['consent_id'][:10]}…")
            purposes = json.loads(item["purposes_json"])
            st.write("**Agreed purposes:** " + ", ".join(CONSENT_PURPOSES.get(x, x) for x in purposes))
            st.write(f"**Granted:** {item['granted_at']}")
            st.write(f"**Expires:** {item['expires_on']}")
            st.write(f"**Status:** {status}")
