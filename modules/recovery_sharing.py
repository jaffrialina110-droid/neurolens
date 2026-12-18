"""Consent-gated, read-only access to narrowly scoped Recovery Space data.

The caller must pass the professional ID from the authenticated session, never
from an untrusted form field. This module rechecks consent and verification on
every request and returns only the explicitly consented purpose.
"""
from __future__ import annotations

from datetime import date
from typing import Any, Callable

from modules.patient_consent import has_active_consent

ALLOWED_PURPOSES = frozenset({"recovery_summary", "recovery_goals"})


def get_consent_scoped_recovery_data(
    patient_user_id: str,
    authenticated_professional_user_id: str,
    purpose: str,
    connection_factory: Callable[[], Any],
    today: date | None = None,
) -> list[dict[str, Any]]:
    """Return only records covered by current, exact-purpose patient consent."""
    if purpose not in ALLOWED_PURPOSES:
        return []
    if not patient_user_id or not authenticated_professional_user_id:
        return []
    if not has_active_consent(
        patient_user_id,
        authenticated_professional_user_id,
        purpose,
        connection_factory,
        today=today,
    ):
        return []

    conn = connection_factory()
    try:
        # Recheck authorization after opening the data connection to narrow
        # the revoke/verification race window before reading protected records.
        if not has_active_consent(
            patient_user_id,
            authenticated_professional_user_id,
            purpose,
            connection_factory,
            today=today,
        ):
            return []

        if purpose == "recovery_summary":
            rows = conn.execute(
                """
                SELECT checkin_date, mood, energy, sleep_quality,
                       craving_level, support_preference
                FROM recovery_checkins
                WHERE user_id = ?
                ORDER BY checkin_date DESC
                LIMIT 30
                """,
                (patient_user_id,),
            ).fetchall()
            return [dict(row) for row in rows]

        rows = conn.execute(
            """
            SELECT goal_key, target_date, status, created_at, updated_at
            FROM recovery_goals
            WHERE user_id = ?
            ORDER BY CASE status WHEN 'Active' THEN 0 ELSE 1 END,
                     COALESCE(target_date, '9999-12-31')
            LIMIT 50
            """,
            (patient_user_id,),
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()
