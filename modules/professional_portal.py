"""Professional portal application intake.

Submitting an application does not create professional privileges. All applications
remain pending until an authorized, documented verification process is implemented.
"""
from __future__ import annotations

import sqlite3
from typing import Any, Callable

import streamlit as st


PROFESSIONAL_TYPES = ["Doctor", "Therapist", "Researcher"]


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
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_professional_applications_status
            ON professional_applications(status, submitted_at)
            """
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
                   issuing_body, registration_number, country, practice_scope,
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
    for field in ("issuing_body", "registration_number"):
        if len(values.get(field, "")) > 200:
            raise ValueError("Verification fields must be 200 characters or fewer.")

    conn = connection_factory()
    try:
        conn.execute(
            """
            INSERT INTO professional_applications (
                user_id, professional_type, full_name, qualifications,
                institution, issuing_body, registration_number, country,
                practice_scope, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'Pending review')
            ON CONFLICT(user_id) DO UPDATE SET
                professional_type=excluded.professional_type,
                full_name=excluded.full_name,
                qualifications=excluded.qualifications,
                institution=excluded.institution,
                issuing_body=excluded.issuing_body,
                registration_number=excluded.registration_number,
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
                values.get("registration_number", "").strip(),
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


def render_professional_portal(\n    user: dict[str, Any],\n    connection_factory: Callable[[], Any],\n    owner_access: bool = False,\n) -> None:
    if not user or not str(user.get("id", "")).strip():
        st.info("Please sign in to access the Professional Portal.")
        return

    init_professional_tables(connection_factory)
    st.title("Professional Portal")
    st.caption("Apply for a separate professional profile on NeuroLens.")
    st.warning(
        "Submitting this form does not verify your identity or credentials, "
        "create a doctor/researcher account, grant patient access, or enable "
        "consultations. All applications remain pending review."
    )
    st.markdown(
        "**Privacy:** Information is stored against your signed-in account. "
        "Do not upload identity documents here; secure document verification "
        "and retention controls have not yet been implemented."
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
        registration_number = st.text_input("Professional registration number (if applicable)", value=existing["registration_number"] if existing else "")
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
                "registration_number": registration_number,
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


REVIEW_STATUSES = ["Pending review", "More information requested", "Rejected", "Verified"]


def list_applications_for_owner(connection_factory: Callable[[], Any]) -> list[dict[str, Any]]:
    """Return limited application fields for the owner review queue."""
    conn = connection_factory()
    try:
        rows = conn.execute(
            """
            SELECT id, user_id, professional_type, full_name, qualifications,
                   institution, issuing_body, registration_number, country,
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
    verification_confirmed: bool = False,
) -> bool:
    """Update review status; 'Verified' requires explicit offline-check attestation."""
    if status not in REVIEW_STATUSES:
        raise ValueError("Invalid review status.")
    if status == "Verified" and not verification_confirmed:
        raise ValueError("Confirm that credentials were checked independently before verification.")
    if len(review_note) > 1000:
        raise ValueError("Review note is too long.")
    conn = connection_factory()
    try:
        cursor = conn.execute(
            """
            UPDATE professional_applications
            SET status = ?, review_note = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (status, review_note.strip(), int(application_id)),
        )
        conn.commit()
        return cursor.rowcount == 1
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def render_owner_review_queue(connection_factory: Callable[[], Any]) -> None:
    """Owner-only review UI. Caller must enforce owner identity."""
    st.subheader("Professional application review")
    st.warning(
        "Owner-only area. Review identity and credentials using an appropriate "
        "independent process. Marking an application Verified records review "
        "status only; it does not grant patient-data access or clinical privileges."
    )
    applications = list_applications_for_owner(connection_factory)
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
    st.write(f"**Registration number:** {selected['registration_number'] or 'Not provided'}")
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
            "I independently checked the applicant's identity and relevant credentials outside NeuroLens."
        )
        review_note = st.text_area("Internal review note (max 1,000 characters)", max_chars=1000)
        save_review = st.form_submit_button("Save review outcome")

    if save_review:
        try:
            updated = update_application_review(
                selected["id"],
                status,
                review_note,
                connection_factory,
                verification_confirmed=verification_confirmed,
            )
            if updated:
                st.success("Review status updated.")
                st.rerun()
            else:
                st.error("Application not found.")
        except (ValueError, sqlite3.Error):
            st.error("Review could not be saved. Check the verification confirmation.")
