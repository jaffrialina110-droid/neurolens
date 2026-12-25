"""Account-scoped export for the main NeuroLens application database.

Exports only the signed-in user's records and an allowlisted set of non-secret
account fields. It never exports password hashes or salts.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Callable


_TABLE_COLUMNS = {
    "user_settings": ("user_id", "language", "created_at"),
    "ai_conversations": ("id", "user_id", "title", "created_at", "updated_at"),
    "ai_messages": ("id", "conversation_id", "user_id", "role", "content", "created_at"),
    "ai_usage_daily": ("user_id", "usage_date", "request_count"),
    "ai_usage_reservations": ("user_id", "usage_date", "status", "created_at"),
    "challenge_results": ("id", "user_id", "challenge_type", "score", "details", "created_at"),
    "journal_entries": ("id", "user_id", "encrypted_content", "created_at", "updated_at"),
    "research_bookmarks": ("id", "user_id", "title", "article_url", "created_at"),
    "appointment_requests": ("id", "user_id", "purpose", "preferred_date", "preferred_time",
                             "contact_method", "status", "created_at"),
    "audit_logs": ("id", "user_id", "action", "created_at"),
    "main_account_deletion_requests": ("request_id", "user_id", "status",
                                       "requested_at", "cancelled_at"),
}
_USER_COLUMNS = ("id", "username", "email", "display_name", "role", "created_at", "active")


def build_main_account_export(user_id: str, connection_factory: Callable[[], Any]) -> str:
    """Return a JSON export scoped to one non-empty account ID."""
    if not isinstance(user_id, str) or not user_id.strip() or len(user_id) > 128:
        raise ValueError("A valid signed-in account is required.")

    conn = connection_factory()
    try:
        # Keep every section on one SQLite read snapshot so concurrent writes
        # cannot produce a mixed-time export. The caller supplies a fresh connection.
        conn.execute("BEGIN")
        user = conn.execute(
            "SELECT " + ", ".join(_USER_COLUMNS) + " FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        if user is None:
            raise ValueError("The account could not be found.")

        export: dict[str, Any] = {
            "export_format": "neurolens-main-account-export-v1",
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "notice": (
                "This export covers the main NeuroLens application database only. "
                "Journal content is included in its stored encrypted form. "
                "It may not include data held by separate modules or external providers."
            ),
            "account": dict(user),
            "records": {},
        }

        for table, configured_columns in _TABLE_COLUMNS.items():
            exists = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                (table,),
            ).fetchone()
            if not exists:
                continue
            actual_columns = {
                row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()
            }
            columns = [name for name in configured_columns if name in actual_columns]
            if "user_id" not in columns:
                continue
            rows = conn.execute(
                f"SELECT {', '.join(columns)} FROM {table} WHERE user_id = ?",
                (user_id,),
            ).fetchall()
            export["records"][table] = [dict(row) for row in rows]

        result = json.dumps(export, ensure_ascii=False, indent=2, default=str)
        conn.commit()
        return result
    finally:
        conn.close()
