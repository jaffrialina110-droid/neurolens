"""Authenticated, non-destructive account deletion requests.

This module records a request only. It does not delete accounts or personal data.
A later deletion executor must follow the approved retention policy and must not
bypass pending financial, audit, or operational retention requirements.
"""
from __future__ import annotations

import secrets
import sqlite3
from contextlib import contextmanager
from typing import Any, Callable, Iterator


@contextmanager
def _connection(connection_factory: Callable[[], Any]) -> Iterator[Any]:
    """Support both storage.get_connection() and raw sqlite connection factories."""
    resource = connection_factory()
    if isinstance(resource, sqlite3.Connection):
        try:
            yield resource
        finally:
            resource.close()
    else:
        # Production storage.get_connection is a contextmanager that commits,
        # rolls back, and closes the underlying connection itself.
        with resource as conn:
            yield conn


def init_account_deletion_tables(connection_factory: Callable[[], Any]) -> None:
    with _connection(connection_factory) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS account_deletion_requests (
                request_id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL UNIQUE,
                status TEXT NOT NULL DEFAULT 'Pending',
                requested_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                cancelled_at TEXT,
                reviewed_at TEXT,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
                CHECK(status IN ('Pending', 'Cancelled', 'Approved for review', 'Completed'))
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_account_deletion_status
            ON account_deletion_requests(status, requested_at)
        """)
        conn.execute("""
            CREATE TRIGGER IF NOT EXISTS prevent_delete_with_pending_request
            BEFORE DELETE ON users
            WHEN EXISTS (
                SELECT 1 FROM account_deletion_requests
                WHERE user_id = OLD.id AND status = 'Pending'
            )
            BEGIN
                SELECT RAISE(ABORT, 'A pending account deletion request must be reviewed first');
            END
        """)
        conn.commit()


def request_account_deletion(
    user_id: int,
    password: str,
    connection_factory: Callable[[], Any],
) -> tuple[bool, str]:
    """Create a pending request after checking the current account password.

    The user ID must come from the authenticated server-side session. This
    function intentionally never deletes the account or any related records.
    """
    if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
        return False, "A valid signed-in account is required."
    if not isinstance(password, str) or not password:
        return False, "Enter your current password to confirm this request."

    from modules.auth import verify_password

    with _connection(connection_factory) as conn:
        try:
            user = conn.execute(
                "SELECT password_hash FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
            if not user or not verify_password(password, user["password_hash"]):
                return False, "Password verification failed. No request was created."

            existing = conn.execute(
                "SELECT request_id, status FROM account_deletion_requests WHERE user_id = ?",
                (user_id,),
            ).fetchone()
            if existing:
                if existing["status"] == "Pending":
                    return True, "A deletion request is already pending review."
                if existing["status"] == "Completed":
                    return False, "This account deletion request is already completed."
                conn.execute(
                    """
                    UPDATE account_deletion_requests
                    SET request_id = ?, status = 'Pending',
                        requested_at = CURRENT_TIMESTAMP,
                        cancelled_at = NULL, reviewed_at = NULL
                    WHERE user_id = ?
                    """,
                    (secrets.token_urlsafe(18), user_id),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO account_deletion_requests(request_id, user_id)
                    VALUES (?, ?)
                    """,
                    (secrets.token_urlsafe(18), user_id),
                )
            conn.commit()
            return True, "Your request was recorded. Your account and data have not been deleted."
        except Exception:
            conn.rollback()
            raise


def cancel_account_deletion_request(
    user_id: int,
    connection_factory: Callable[[], Any],
) -> bool:
    """Cancel only the requesting account's still-pending deletion request."""
    if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
        return False
    with _connection(connection_factory) as conn:
        try:
            cursor = conn.execute(
                """
                UPDATE account_deletion_requests
                SET status = 'Cancelled', cancelled_at = CURRENT_TIMESTAMP
                WHERE user_id = ? AND status = 'Pending'
                """,
                (user_id,),
            )
            conn.commit()
            return cursor.rowcount == 1
        except Exception:
            conn.rollback()
            raise


def get_account_deletion_request(
    user_id: int,
    connection_factory: Callable[[], Any],
) -> dict[str, Any] | None:
    """Return only the current account's own deletion-request status."""
    if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
        return None
    with _connection(connection_factory) as conn:
        row = conn.execute(
            """
            SELECT request_id, status, requested_at, cancelled_at, reviewed_at
            FROM account_deletion_requests
            WHERE user_id = ?
            """,
            (user_id,),
        ).fetchone()
        return dict(row) if row else None
