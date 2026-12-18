"""Consent-gated, read-only access to narrowly scoped Recovery Space data.

The caller must pass the professional ID from the authenticated session, never
from an untrusted form field. Authorization and data selection run on one
connection in one read transaction so they use the same database snapshot.
"""
from __future__ import annotations

import json
from datetime import date
from typing import Any, Callable

ALLOWED_PURPOSES = frozenset({"recovery_summary", "recovery_goals"})


def get_consent_scoped_recovery_data(
    patient_user_id: str,
    authenticated_professional_user_id: str,
    purpose: str,
    connection_factory: Callable[[], Any],
    today: date | None = None,
) -> list[dict[str, Any]]:
    """Return only records covered by current, exact-purpose patient consent.

    The professional ID is a trusted server-side session identity. Never pass
    an ID collected from a form, URL parameter, or other client-controlled input.
    """
    if (
        purpose not in ALLOWED_PURPOSES
        or not patient_user_id
        or not authenticated_professional_user_id
        or patient_user_id == authenticated_professional_user_id
    ):
        return []

    conn = connection_factory()
    try:
        # Keep consent verification and protected-data selection in one
        # read transaction, avoiding separate-connection authorization checks.
        conn.execute("BEGIN")
        consent_rows = conn.execute(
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
                authenticated_professional_user_id,
                (today or date.today()).isoformat(),
            ),
        ).fetchall()

        authorized = False
        for row in consent_rows:
            try:
                purposes = json.loads(row["purposes_json"])
            except (TypeError, ValueError):
                continue
            if isinstance(purposes, list) and purpose in purposes:
                authorized = True
                break
        if not authorized:
            conn.rollback()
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
        else:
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
        result = [dict(row) for row in rows]
        conn.commit()
        return result
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
