"""Explicit-field JSON export for a user's own Recovery Space records."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any


def build_recovery_data_export(
    checkins: list[dict[str, Any]],
    goals: list[dict[str, Any]],
) -> str:
    """Serialize already user-scoped records; never accept or expose other users' data."""
    if not isinstance(checkins, list) or not isinstance(goals, list):
        raise ValueError("Recovery records must be lists.")

    safe_checkins = []
    for row in checkins:
        if not isinstance(row, dict):
            raise ValueError("Invalid check-in record.")
        fields = (
            "checkin_date", "mood", "energy", "craving_level",
            "sleep_quality", "support_preference", "created_at", "updated_at",
        )
        if any(field not in row for field in fields):
            raise ValueError("Incomplete check-in record.")
        safe_checkins.append({field: row[field] for field in fields})

    safe_goals = []
    for row in goals:
        if not isinstance(row, dict):
            raise ValueError("Invalid goal record.")
        fields = ("goal_key", "target_date", "status", "created_at", "updated_at")
        if any(field not in row for field in fields):
            raise ValueError("Incomplete goal record.")
        safe_goals.append({field: row[field] for field in fields})

    payload = {
        "export_format": "neurolens-recovery-space-v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "notice": (
            "This file contains personal, self-reported recovery information. "
            "It is not encrypted. Store it securely and share it only with "
            "people you trust. These records are not a diagnosis or clinical assessment."
        ),
        "checkins": safe_checkins,
        "goals": safe_goals,
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)
