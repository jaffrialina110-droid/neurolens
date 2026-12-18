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
        if existing:
            conn.execute("""
                UPDATE main_account_deletion_requests
                SET request_id = ?, status = 'Pending',
                    requested_at = CURRENT_TIMESTAMP, cancelled_at = NULL
                WHERE user_id = ?
            """, (secrets.token_urlsafe(18), user_id))
        else:
            conn.execute("""
                INSERT INTO main_account_deletion_requests(request_id, user_id)
                VALUES (?, ?)
            """, (secrets.token_urlsafe(18), user_id))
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
        cursor = conn.execute("""
            UPDATE main_account_deletion_requests
            SET status = 'Cancelled', cancelled_at = CURRENT_TIMESTAMP
            WHERE user_id = ? AND status = 'Pending'
        """, (user_id,))
        conn.commit()
        return cursor.rowcount == 1
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def render_main_account_deletion(user: dict[str, Any], connection_factory, password_verifier) -> None:
    init_main_account_deletion(connection_factory)
    st.divider()
    with st.expander("Request account deletion"):
        st.warning(
            "This submits a request only. It does not immediately delete your account, "
            "recovery information, appointments, financial records, backups, or provider data."
        )
        current = get_main_deletion_request(str(user.get("id", "")), connection_factory)
        if current and current["status"] == "Pending":
            st.info(f"Request pending since {current['requested_at']}.")
            if st.button("Cancel deletion request", key="cancel_main_deletion"):
                if cancel_main_account_deletion(str(user["id"]), connection_factory):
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
                    ok, message = request_main_account_deletion(
                        str(user["id"]), password, connection_factory, password_verifier
                    )
                    (st.success if ok else st.error)(message)
                    if ok:
                        st.rerun()
