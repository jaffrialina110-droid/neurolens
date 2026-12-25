"""Account deletion request intake for NeuroLens' main app account schema.

This records/cancels a request only. It never deletes user data.
"""
from __future__ import annotations

import secrets
import sqlite3
from typing import Any, Callable
import streamlit as st


def _valid_user_id(user_id: Any) -> bool:
    return isinstance(user_id, str) and bool(user_id.strip()) and len(user_id) <= 128


def init_main_account_deletion(connection_factory: Callable[[], Any]) -> None:
    conn = connection_factory()
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS main_account_deletion_requests (
                request_id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL UNIQUE,
                status TEXT NOT NULL DEFAULT 'Pending',
                requested_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                cancelled_at TEXT,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
                CHECK(status IN ('Pending', 'Cancelled'))
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_main_account_deletion_status
            ON main_account_deletion_requests(status, requested_at)
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS main_account_deletion_audit (
                event_id TEXT PRIMARY KEY,
                request_id TEXT NOT NULL,
                subject_user_id TEXT NOT NULL,
                actor_user_id TEXT NOT NULL,
                action TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CHECK(action IN ('request_submitted', 'request_reopened',
                                 'request_cancelled', 'retention_review_acknowledged'))
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_main_deletion_audit_request
            ON main_account_deletion_audit(request_id, created_at)
        """)
        conn.execute("""
            CREATE TRIGGER IF NOT EXISTS prevent_main_deletion_audit_update
            BEFORE UPDATE ON main_account_deletion_audit
            BEGIN
                SELECT RAISE(ABORT, 'Deletion audit events are append-only');
            END
        """)
        conn.execute("""
            CREATE TRIGGER IF NOT EXISTS prevent_main_deletion_audit_delete
            BEFORE DELETE ON main_account_deletion_audit
            BEGIN
                SELECT RAISE(ABORT, 'Deletion audit events are append-only');
            END
        """)
        conn.execute("""
            CREATE TRIGGER IF NOT EXISTS prevent_main_user_delete_pending_request
            BEFORE DELETE ON users
            WHEN EXISTS (
                SELECT 1 FROM main_account_deletion_requests
                WHERE user_id = OLD.id AND status = 'Pending'
            )
            BEGIN
                SELECT RAISE(ABORT, 'A pending deletion request must be cancelled or reviewed');
            END
        """)
        conn.commit()
    finally:
        conn.close()



def _write_deletion_audit(
    conn: Any,
    request_id: str,
    subject_user_id: str,
    actor_user_id: str,
    action: str,
) -> None:
    """Append a minimal audit event in the caller's transaction."""
    conn.execute("""
        INSERT INTO main_account_deletion_audit (
            event_id, request_id, subject_user_id, actor_user_id, action
        ) VALUES (?, ?, ?, ?, ?)
    """, (
        secrets.token_hex(16), request_id, subject_user_id, actor_user_id, action
    ))


def is_main_account_active(user_id: str, connection_factory: Callable[[], Any]) -> bool:
    """Return whether the main-app account exists and is active; fail closed on DB errors."""
    if not _valid_user_id(user_id):
        return False
    conn = None
    try:
        conn = connection_factory()
        row = conn.execute(
            "SELECT active FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        return bool(row and row["active"] == 1)
    except Exception:
        return False
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def get_main_deletion_request(user_id: str, connection_factory: Callable[[], Any]):
    if not _valid_user_id(user_id):
        return None
    conn = connection_factory()
    try:
        row = conn.execute("""
            SELECT request_id, status, requested_at, cancelled_at
            FROM main_account_deletion_requests WHERE user_id = ?
        """, (user_id,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def request_main_account_deletion(
    user_id: str,
    password: str,
    connection_factory: Callable[[], Any],
    password_verifier: Callable[[str, str, str], bool],
) -> tuple[bool, str]:
    if not _valid_user_id(user_id):
        return False, "A valid signed-in account is required."
    if not isinstance(password, str) or not password:
        return False, "Enter your current password."
    conn = connection_factory()
    try:
        user = conn.execute(
            "SELECT password_hash, password_salt FROM users WHERE id = ? AND active = 1",
            (user_id,),
        ).fetchone()
        if not user or not password_verifier(password, user["password_salt"], user["password_hash"]):
            return False, "Password verification failed. No request was created."
        existing = conn.execute(
            "SELECT request_id, status FROM main_account_deletion_requests WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        if existing and existing["status"] == "Pending":
            return True, "A deletion request is already pending."
        request_id = secrets.token_urlsafe(18)
        if existing:
            conn.execute("""
                UPDATE main_account_deletion_requests
                SET request_id = ?, status = 'Pending',
                    requested_at = CURRENT_TIMESTAMP, cancelled_at = NULL
                WHERE user_id = ?
            """, (request_id, user_id))
            action = "request_reopened"
        else:
            conn.execute("""
                INSERT INTO main_account_deletion_requests(request_id, user_id)
                VALUES (?, ?)
            """, (request_id, user_id))
            action = "request_submitted"
        _write_deletion_audit(conn, request_id, user_id, user_id, action)
        conn.commit()
        return True, "Request recorded. Your account and data have NOT been deleted."
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def cancel_main_account_deletion(user_id: str, connection_factory: Callable[[], Any]) -> bool:
    if not _valid_user_id(user_id):
        return False
    conn = connection_factory()
    try:
        pending = conn.execute("""
            SELECT request_id FROM main_account_deletion_requests
            WHERE user_id = ? AND status = 'Pending'
        """, (user_id,)).fetchone()
        if not pending:
            return False
        cursor = conn.execute("""
            UPDATE main_account_deletion_requests
            SET status = 'Cancelled', cancelled_at = CURRENT_TIMESTAMP
            WHERE user_id = ? AND status = 'Pending'
        """, (user_id,))
        if cursor.rowcount == 1:
            _write_deletion_audit(
                conn, pending["request_id"], user_id, user_id, "request_cancelled"
            )
        conn.commit()
        return cursor.rowcount == 1
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def render_main_account_deletion(user: dict[str, Any], connection_factory, password_verifier) -> None:
    try:
        init_main_account_deletion(connection_factory)
        current = get_main_deletion_request(str(user.get("id", "")), connection_factory)
    except Exception:
        st.error("Account deletion requests are temporarily unavailable. Please try again later.")
        return

    st.divider()
    with st.expander("Request account deletion"):
        st.warning(
            "This submits a request only. It does not immediately delete your account, "
            "recovery information, appointments, financial records, backups, or provider data."
        )
        if current and current["status"] == "Pending":
            st.info(f"Request pending since {current['requested_at']}.")
            if st.button("Cancel deletion request", key="cancel_main_deletion"):
                try:
                    cancelled = cancel_main_account_deletion(str(user["id"]), connection_factory)
                except Exception:
                    st.error("The request could not be cancelled. Please try again later.")
                    return
                if cancelled:
                    st.success("Your request was cancelled.")
                    st.rerun()
                else:
                    st.error("The request could not be cancelled.")
        else:
            password = st.text_input(
                "Current password to confirm", type="password",
                key="main_deletion_password"
            )
            confirm = st.checkbox(
                "I understand this is a request and does not immediately erase my data.",
                key="main_deletion_confirm"
            )
            if st.button("Submit deletion request", key="submit_main_deletion"):
                if not confirm:
                    st.error("Please confirm that you understand the request process.")
                else:
                    try:
                        ok, message = request_main_account_deletion(
                            str(user["id"]), password, connection_factory, password_verifier
                        )
                    except Exception:
                        st.error("Your request could not be submitted. Please try again later.")
                        return
                    (st.success if ok else st.error)(message)
                    if ok:
                        st.rerun()



def _owner_identity_matches_database(
    owner_user: dict[str, Any],
    configured_owner_email: str,
    conn: Any,
) -> bool:
    """Check owner ID, configured email and active status on an open connection."""
    owner_email = str(configured_owner_email or "").strip().lower()
    owner_id = str((owner_user or {}).get("id", "") or "")
    signed_in_email = str((owner_user or {}).get("email", "") or "").strip().lower()
    if not owner_email or not _valid_user_id(owner_id) or signed_in_email != owner_email:
        return False

    row = conn.execute(
        "SELECT 1 FROM users WHERE id = ? AND lower(email) = ? AND active = 1",
        (owner_id, owner_email),
    ).fetchone()
    return row is not None


def _is_configured_active_owner(
    owner_user: dict[str, Any],
    configured_owner_email: str,
    connection_factory: Callable[[], Any],
) -> bool:
    """Verify the supplied owner identity against an active database account."""
    conn = connection_factory()
    try:
        return _owner_identity_matches_database(owner_user, configured_owner_email, conn)
    finally:
        conn.close()


def record_main_deletion_review(
    request_id: str,
    owner_user: dict[str, Any],
    configured_owner_email: str,
    connection_factory: Callable[[], Any],
) -> bool:
    """Record a retention-review acknowledgement for a pending request only."""
    if not isinstance(request_id, str) or not request_id.strip():
        return False
    owner_email = str(configured_owner_email or "").strip().lower()
    signed_in_email = str((owner_user or {}).get("email", "") or "").strip().lower()
    owner_id = str((owner_user or {}).get("id", "") or "")
    conn = connection_factory()
    try:
        # Serialize the pending-request check and review insert against concurrent cancellation.
        conn.execute("BEGIN IMMEDIATE")
        # Revalidate owner and write the acknowledgement in the same DB transaction.
        if not _owner_identity_matches_database(owner_user, configured_owner_email, conn):
            return False
        pending = conn.execute("""
            SELECT 1 FROM main_account_deletion_requests
            WHERE request_id = ? AND status = 'Pending'
        """, (request_id,)).fetchone()
        if not pending:
            return False
        conn.execute("""
            CREATE TABLE IF NOT EXISTS main_account_deletion_reviews (
                review_id TEXT PRIMARY KEY,
                request_id TEXT NOT NULL UNIQUE,
                reviewer_user_id TEXT NOT NULL,
                reviewer_email TEXT NOT NULL,
                review_outcome TEXT NOT NULL,
                reviewed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CHECK(review_outcome = 'Retention review required; deletion not approved')
            )
        """)

        conn.execute("""
            CREATE TRIGGER IF NOT EXISTS prevent_main_deletion_review_update
            BEFORE UPDATE ON main_account_deletion_reviews
            BEGIN
                SELECT RAISE(ABORT, 'Deletion review records are immutable');
            END
        """)
        conn.execute("""
            CREATE TRIGGER IF NOT EXISTS prevent_main_deletion_review_delete
            BEFORE DELETE ON main_account_deletion_reviews
            BEGIN
                SELECT RAISE(ABORT, 'Deletion review records are immutable');
            END
        """)
        subject = conn.execute("""
            SELECT user_id FROM main_account_deletion_requests
            WHERE request_id = ? AND status = 'Pending'
        """, (request_id,)).fetchone()
        cursor = conn.execute("""
            INSERT OR IGNORE INTO main_account_deletion_reviews (
                review_id, request_id, reviewer_user_id,
                reviewer_email, review_outcome
            ) VALUES (?, ?, ?, ?, ?)
        """, (
            secrets.token_hex(16), request_id, owner_id, signed_in_email,
            "Retention review required; deletion not approved",
        ))
        if cursor.rowcount == 1:
            _write_deletion_audit(
                conn, request_id, subject["user_id"], owner_id,
                "retention_review_acknowledged",
            )
        conn.commit()
        return cursor.rowcount == 1
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def render_owner_deletion_review(
    owner_user: dict[str, Any],
    configured_owner_email: str,
    connection_factory: Callable[[], Any],
) -> None:
    """Owner-only review acknowledgement; never approves or executes deletion."""
    try:
        if not _is_configured_active_owner(owner_user, configured_owner_email, connection_factory):
            st.error("Access denied. Active configured NeuroLens owner account required.")
            return

        conn = connection_factory()
        try:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS main_account_deletion_reviews (
                    review_id TEXT PRIMARY KEY,
                    request_id TEXT NOT NULL UNIQUE,
                    reviewer_user_id TEXT NOT NULL,
                    reviewer_email TEXT NOT NULL,
                    review_outcome TEXT NOT NULL,
                    reviewed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    CHECK(review_outcome = 'Retention review required; deletion not approved')
                )
            """)

            conn.execute("""
                CREATE TRIGGER IF NOT EXISTS prevent_main_deletion_review_update
                BEFORE UPDATE ON main_account_deletion_reviews
                BEGIN
                    SELECT RAISE(ABORT, 'Deletion review records are immutable');
                END
            """)
            conn.execute("""
                CREATE TRIGGER IF NOT EXISTS prevent_main_deletion_review_delete
                BEFORE DELETE ON main_account_deletion_reviews
                BEGIN
                    SELECT RAISE(ABORT, 'Deletion review records are immutable');
                END
            """)
            conn.commit()
            rows = conn.execute("""
                SELECT r.request_id, r.user_id, u.email, u.display_name,
                       r.requested_at, r.status,
                       v.reviewer_email, v.reviewed_at, v.review_outcome
                FROM main_account_deletion_requests r
                LEFT JOIN users u ON u.id = r.user_id
                LEFT JOIN main_account_deletion_reviews v ON v.request_id = r.request_id
                WHERE r.status = 'Pending'
                ORDER BY r.requested_at ASC
            """).fetchall()
        finally:
            conn.close()
    except Exception:
        st.error("The deletion review is temporarily unavailable. Please try again later.")
        return

    st.subheader("Account deletion requests")
    st.warning(
        "This is an administrative review acknowledgement only. "
        "It does not approve, execute, or erase an account or its data."
    )
    if not rows:
        st.info("No pending account deletion requests.")
        return

    for row in rows:
        item = dict(row)
        with st.expander(
            f"Request {item['request_id'][:8]} · {item['display_name'] or 'Account'}"
        ):
            st.write("Account email:", item["email"] or "Unavailable")
            st.write("Requested:", item["requested_at"])
            st.write("Status:", item["status"])
            if item["reviewed_at"]:
                st.info(
                    f"Reviewed by {item['reviewer_email']} on {item['reviewed_at']}. "
                    "Deletion remains unapproved."
                )
            else:
                if st.button(
                    "Acknowledge retention review required",
                    key=f"ack_deletion_{item['request_id']}",
                ):
                    try:
                        recorded = record_main_deletion_review(
                            item["request_id"], owner_user,
                            configured_owner_email, connection_factory
                        )
                    except Exception:
                        st.error("The review acknowledgement could not be recorded. Please try again later.")
                        return
                    if recorded:
                        st.success("Review acknowledgement recorded. Deletion is still not approved.")
                        st.rerun()
                    else:
                        st.info("This request has already been reviewed or is no longer pending.")
