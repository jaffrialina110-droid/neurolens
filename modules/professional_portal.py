"""Professional portal application intake.

Submitting an application does not create professional privileges. All applications
remain pending until an authorized owner review is completed.
"""
from __future__ import annotations

import sqlite3
from typing import Any, Callable

import streamlit as st


PROFESSIONAL_TYPES = ["Doctor", "Therapist", "Researcher"]


def _is_owner(user: dict[str, Any] | None, owner_email: str) -> bool:
    expected = str(owner_email or "").strip().lower()
    actual = str(user.get("email", "") or "").strip().lower() if isinstance(user, dict) else ""
    return bool(expected and actual and actual == expected)


def _require_owner(user: dict[str, Any] | None, owner_email: str) -> None:
    expected = str(owner_email or "").strip().lower()
    actual = str(user.get("email", "") or "").strip().lower() if isinstance(user, dict) else ""
    if not expected or not actual or actual != expected:
        raise PermissionError("Owner authorization is required.")



def init_professional_tables(connection_factory: Callable[[], Any]) -> None:
    conn = connection_factory()
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS professional_applications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL UNIQUE,
                professional_type TEXT NOT NULL,
                full_name TEXT NOT NULL,
                qualifications TEXT NOT NULL,
                institution TEXT NOT NULL,
                issuing_body TEXT,
                registration_number TEXT,
                country TEXT NOT NULL,
                practice_scope TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Pending review',
                submitted_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """
        )
        columns = {row[1] for row in conn.execute("PRAGMA table_info(professional_applications)").fetchall()}
        if "review_note" not in columns:
            conn.execute("ALTER TABLE professional_applications ADD COLUMN review_note TEXT NOT NULL DEFAULT ''")
        # Registration identifiers are not collected in this prototype.
        # Clear legacy values rather than retaining them in plaintext.
        if "registration_number" in columns:
            conn.execute("UPDATE professional_applications SET registration_number = NULL")
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_professional_applications_status
            ON professional_applications(status, submitted_at)
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS professional_review_audit (
                audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
                application_id INTEGER NOT NULL,
                owner_user_id TEXT NOT NULL,
                owner_email TEXT NOT NULL,
                previous_status TEXT NOT NULL,
                new_status TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_professional_review_audit_created "
            "ON professional_review_audit(created_at DESC)"
        )
        conn.commit()
    finally:
        conn.close()


def get_application(user_id: str | int, connection_factory: Callable[[], Any]) -> dict[str, Any] | None:
    if user_id is None or not str(user_id).strip():
        raise ValueError("A signed-in account is required.")
    conn = connection_factory()
    try:
        row = conn.execute(
            """
            SELECT professional_type, full_name, qualifications, institution,
                   issuing_body, country, practice_scope,
                   status, submitted_at
            FROM professional_applications
            WHERE user_id = ?
            """,
            (user_id,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def save_application(
    user_id: str | int,
    values: dict[str, str],
    connection_factory: Callable[[], Any],
) -> None:
    if user_id is None or not str(user_id).strip():
        raise ValueError("A signed-in account is required.")
    if values.get("professional_type") not in PROFESSIONAL_TYPES:
        raise ValueError("Choose a valid professional category.")
    required = ("full_name", "qualifications", "institution", "country", "practice_scope")
    for field in required:
        value = values.get(field, "").strip()
        if not value or len(value) > 500:
            raise ValueError("Complete all required fields (maximum 500 characters each).")
    for field in ("issuing_body",):
        if len(values.get(field, "")) > 200:
            raise ValueError("Verification fields must be 200 characters or fewer.")

    conn = connection_factory()
    try:
        conn.execute(
            """
            INSERT INTO professional_applications (
                user_id, professional_type, full_name, qualifications,
                institution, issuing_body, country, practice_scope, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Pending review')
            ON CONFLICT(user_id) DO UPDATE SET
                professional_type=excluded.professional_type,
                full_name=excluded.full_name,
                qualifications=excluded.qualifications,
                institution=excluded.institution,
                issuing_body=excluded.issuing_body,
                country=excluded.country,
                practice_scope=excluded.practice_scope,
                status='Pending review',
                updated_at=CURRENT_TIMESTAMP
            """,
            (
                user_id,
                values["professional_type"],
                values["full_name"].strip(),
                values["qualifications"].strip(),
                values["institution"].strip(),
                values.get("issuing_body", "").strip(),
                values["country"].strip(),
                values["practice_scope"].strip(),
            ),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def render_professional_portal(
    user: dict[str, Any],
    connection_factory: Callable[[], Any],
    owner_access: bool = False,
    owner_email: str = "",
) -> None:
    if not user or not str(user.get("id", "")).strip():
        st.info("Please sign in to access the Professional Portal.")
        return

    init_professional_tables(connection_factory)
    st.title("Professional Portal")
    st.caption("Apply for a separate professional profile on NeuroLens.")
    st.warning(
        "Submitting this form does not verify your identity or credentials, "
        "create a doctor/researcher account, grant patient access, or enable "
        "consultations. Applications require owner review before any future professional privileges can be considered."
    )
    st.markdown(
        "**Privacy:** Basic application details are stored against your signed-in account. "
        "Do not enter licence numbers or upload identity documents here; secure "
        "credential storage and document verification are not yet implemented."
    )

    existing = get_application(user["id"], connection_factory)
    if existing:
        st.subheader("Your application status")
        st.metric("Status", existing["status"])
        st.caption(f"Submitted: {existing['submitted_at']}")
        st.caption(
            "You can update the details below. Any update returns the application "
            "to Pending review."
        )

        if existing["status"] == "Verified":
            st.divider()
            st.subheader("Verified Professional Dashboard")
            st.success("Your professional application has been marked Verified.")
            st.write(f"**Professional type:** {existing['professional_type']}")
            st.write(f"**Qualifications:** {existing['qualifications']}")
            st.write(f"**Institution:** {existing['institution']}")
            st.write(f"**Country:** {existing['country']}")
            st.write(f"**Professional scope:** {existing['practice_scope']}")
            st.info(
                "This is a profile summary only. Patient records, patient contact, "
                "appointment bookings, and consultation payments are not enabled."
            )

    with st.form("professional_application_form"):
        professional_type = st.selectbox(
            "Professional category",
            PROFESSIONAL_TYPES,
            index=(
                PROFESSIONAL_TYPES.index(existing["professional_type"])
                if existing and existing["professional_type"] in PROFESSIONAL_TYPES
                else 0
            ),
        )
        full_name = st.text_input("Full name", value=existing["full_name"] if existing else "")
        qualifications = st.text_input("Qualifications", value=existing["qualifications"] if existing else "")
        institution = st.text_input("Institution / organization", value=existing["institution"] if existing else "")
        issuing_body = st.text_input("Licensing / credential issuing body (if applicable)", value=existing["issuing_body"] if existing else "")
        country = st.text_input("Country of practice / work", value=existing["country"] if existing else "")
        practice_scope = st.text_area(
            "Describe your professional or research scope",
            value=existing["practice_scope"] if existing else "",
            max_chars=500,
        )
        confirmed = st.checkbox(
            "I confirm these details are accurate and understand that submission is not verification."
        )
        submitted = st.form_submit_button("Submit professional application")

    if submitted:
        if not confirmed:
            st.error("Please confirm the declaration before submitting.")
        else:
            values = {
                "professional_type": professional_type,
                "full_name": full_name,
                "qualifications": qualifications,
                "institution": institution,
                "issuing_body": issuing_body,
                "country": country,
                "practice_scope": practice_scope,
            }
            try:
                save_application(user["id"], values, connection_factory)
                st.success("Application saved with status: Pending review.")
                st.rerun()
            except (ValueError, sqlite3.Error):
                st.error("The application could not be saved. Check the required fields and try again.")

    st.divider()
    st.subheader("Not available yet")
    st.write(
        "- Credential document upload and independent verification\n"
        "- Verified professional dashboards and patient-consent workflows\n"
        "- Appointment marketplace, payment collection, payouts, and commission ledger"
    )
    if owner_access and _is_owner(user, owner_email):
        st.divider()
        render_owner_review_queue(user, owner_email, connection_factory)


REVIEW_STATUSES = ["Pending review", "More information requested", "Rejected", "Verified", "Suspended"]


def list_applications_for_owner(
    user: dict[str, Any], owner_email: str, connection_factory: Callable[[], Any]
) -> list[dict[str, Any]]:
    """Return limited application fields only to the configured owner."""
    _require_owner(user, owner_email)
    conn = connection_factory()
    try:
        rows = conn.execute(
            """
            SELECT id, user_id, professional_type, full_name, qualifications,
                   institution, issuing_body, country,
                   practice_scope, status, submitted_at, updated_at, review_note
            FROM professional_applications
            ORDER BY CASE status WHEN 'Pending review' THEN 0 ELSE 1 END,
                     submitted_at ASC
            """
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def update_application_review(
    application_id: int,
    status: str,
    review_note: str,
    connection_factory: Callable[[], Any],
    owner_user: dict[str, Any],
    owner_email: str,
    verification_confirmed: bool = False,
) -> bool:
    """Update review status only for the configured owner."""
    _require_owner(owner_user, owner_email)
    if status not in REVIEW_STATUSES:
        raise ValueError("Invalid review status.")
    if status == "Verified" and not verification_confirmed:
        raise ValueError("Confirm that credentials were checked independently before verification or reactivation.")
    if len(review_note) > 1000:
        raise ValueError("Review note is too long.")
    conn = connection_factory()
    try:
        current = conn.execute(
            "SELECT status FROM professional_applications WHERE id = ?",
            (int(application_id),),
        ).fetchone()
        if not current:
            return False
        previous_status = str(current["status"] if hasattr(current, "keys") else current[0])
        cursor = conn.execute(
            """
            UPDATE professional_applications
            SET status = ?, review_note = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (status, review_note.strip(), int(application_id)),
        )
        if cursor.rowcount != 1:
            conn.rollback()
            return False
        conn.execute(
            """
            INSERT INTO professional_review_audit (
                application_id, owner_user_id, owner_email,
                previous_status, new_status
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (
                int(application_id),
                str(owner_user.get("id", "")),
                str(owner_user.get("email", "")).strip().lower(),
                previous_status,
                status,
            ),
        )
        # Existing requests are explicitly marked unavailable when a professional
        # is suspended. Keep this in the same transaction as the status change.
        if status == "Suspended":
            tables = {
                row[0] for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            if "secure_appointment_requests" in tables:
                professional_user_id = str(conn.execute(
                    "SELECT user_id FROM professional_applications WHERE id = ?",
                    (int(application_id),),
                ).fetchone()[0])
                affected = conn.execute(
                    """
                    SELECT request_id, patient_user_id, status
                    FROM secure_appointment_requests
                    WHERE professional_user_id = ?
                      AND status IN ('Pending', 'Accepted')
                    """,
                    (professional_user_id,),
                ).fetchall()
                conn.execute(
                    """
                    UPDATE secure_appointment_requests
                    SET status = 'Professional unavailable',
                        cancel_reason = 'Professional account unavailable',
                        reschedule_date = NULL,
                        reschedule_time = NULL,
                        reschedule_status = 'Unavailable',
                        updated_at = CURRENT_TIMESTAMP
                    WHERE professional_user_id = ?
                      AND status IN ('Pending', 'Accepted')
                    """,
                    (professional_user_id,),
                )
                if "appointment_status_history" in tables:
                    for appointment in affected:
                        conn.execute(
                            """
                            INSERT INTO appointment_status_history
                            (request_id, actor_user_id, event_type, previous_status, new_status)
                            VALUES (?, ?, 'Professional account suspended', ?, 'Professional unavailable')
                            """,
                            (
                                appointment["request_id"],
                                str(owner_user.get("id", "")),
                                appointment["status"],
                            ),
                        )
                if "appointment_notifications" in tables:
                    for appointment in affected:
                        conn.execute(
                            """
                            INSERT INTO appointment_notifications
                            (recipient_user_id, request_id, message)
                            VALUES (?, ?, ?)
                            """,
                            (
                                appointment["patient_user_id"],
                                appointment["request_id"],
                                "Your appointment is unavailable because the professional account was suspended.",
                            ),
                        )
        conn.commit()
        return True
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def list_professional_review_audit(
    owner_user: dict[str, Any], owner_email: str,
    connection_factory: Callable[[], Any], limit: int = 50
) -> list[dict[str, Any]]:
    """Return a bounded review audit history to the configured owner only."""
    _require_owner(owner_user, owner_email)
    safe_limit = max(1, min(int(limit), 200))
    conn = connection_factory()
    try:
        rows = conn.execute(
            """
            SELECT application_id, owner_user_id, owner_email,
                   previous_status, new_status, created_at
            FROM professional_review_audit
            ORDER BY audit_id DESC
            LIMIT ?
            """,
            (safe_limit,),
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def render_owner_review_queue(
    owner_user: dict[str, Any], owner_email: str, connection_factory: Callable[[], Any]
) -> None:
    """Owner-only review UI with authorization enforced in this module."""
    _require_owner(owner_user, owner_email)
    st.subheader("Professional application review")
    st.warning(
        "Owner-only area. Review identity and credentials using an appropriate "
        "independent process. Verified records review status only; it does not "
        "grant patient-data access or clinical privileges. Suspended professionals "
        "are excluded from consent and appointment eligibility checks."
    )
    audit_rows = list_professional_review_audit(owner_user, owner_email, connection_factory)
    with st.expander("Recent review audit history"):
        if audit_rows:
            st.dataframe(audit_rows, use_container_width=True, hide_index=True)
        else:
            st.caption("No review actions have been recorded yet.")

    applications = list_applications_for_owner(owner_user, owner_email, connection_factory)
    if not applications:
        st.caption("No professional applications have been submitted.")
        return

    labels = {
        f"#{item['id']} · {item['full_name']} · {item['professional_type']} · {item['status']}": item
        for item in applications
    }
    selected_label = st.selectbox("Select an application", list(labels), key="owner_professional_review")
    selected = labels[selected_label]
    st.markdown(f"**Applicant:** {selected['full_name']}")
    st.write(f"**Category:** {selected['professional_type']}")
    st.write(f"**Qualifications:** {selected['qualifications']}")
    st.write(f"**Institution:** {selected['institution']}")
    st.write(f"**Country:** {selected['country']}")
    st.write(f"**Issuing body:** {selected['issuing_body'] or 'Not provided'}")
    st.write(f"**Scope:** {selected['practice_scope']}")
    st.caption(f"Account ID: {selected['user_id']} · Submitted: {selected['submitted_at']}")
    if selected.get("review_note"):
        st.caption(f"Previous review note: {selected['review_note']}")

    with st.form("owner_professional_review_form"):
        status = st.selectbox(
            "Review outcome",
            REVIEW_STATUSES,
            index=REVIEW_STATUSES.index(selected["status"])
            if selected["status"] in REVIEW_STATUSES else 0,
        )
        verification_confirmed = st.checkbox(
            "I independently checked the applicant's identity and relevant credentials outside NeuroLens (required for verification/reactivation)."
        )
        review_note = st.text_area("Internal review note (max 1,000 characters)", max_chars=1000)
        if status == "Suspended":
            st.warning("Suspension immediately removes this professional from Verified-only consent and appointment eligibility.")
        save_review = st.form_submit_button("Save review outcome")

    if save_review:
        try:
            updated = update_application_review(
                selected["id"],
                status,
                review_note,
                connection_factory,
                owner_user=owner_user,
                owner_email=owner_email,
                verification_confirmed=verification_confirmed,
            )
            if updated:
                st.success("Review status updated.")
                st.rerun()
            else:
                st.error("Application not found.")
        except (ValueError, sqlite3.Error):
            st.error("Review could not be saved. Check the verification confirmation.")
