"""Pure helpers for validating cognitive progress data."""

import json
import math


def normalize_cognitive_score(value):
    """Return a finite numeric score, or None for invalid/unscored values."""
    if value is None or isinstance(value, bool):
        return None

    try:
        score = float(value)
    except (TypeError, ValueError, OverflowError):
        return None

    return score if math.isfinite(score) else None


def normalize_response_time_ms(value):
    """Return a finite non-negative response time in ms, or None."""
    if value is None or isinstance(value, bool):
        return None

    try:
        response_time = float(value)
    except (TypeError, ValueError, OverflowError):
        return None

    if not math.isfinite(response_time) or response_time < 0:
        return None

    return response_time


def normalize_cognitive_rounds(value):
    """Return safe round-history rows, skipping malformed entries."""
    if not isinstance(value, list):
        return []

    normalized = []
    for item in value:
        if not isinstance(item, dict):
            continue

        raw_round = item.get("round")
        round_number = None
        if raw_round is not None and not isinstance(raw_round, bool):
            try:
                candidate = float(raw_round)
                if math.isfinite(candidate) and candidate >= 1 and candidate.is_integer():
                    round_number = int(candidate)
            except (TypeError, ValueError, OverflowError):
                pass

        accuracy = normalize_cognitive_score(item.get("accuracy_percent"))
        if accuracy is not None and not 0 <= accuracy <= 100:
            accuracy = None
        response_time = normalize_response_time_ms(item.get("response_time_ms"))

        if round_number is None and accuracy is None and response_time is None:
            continue

        normalized.append({
            "round": round_number,
            "accuracy_percent": accuracy,
            "response_time_ms": response_time,
        })

    return normalized


def parse_cognitive_details(value):
    """Return challenge details as a dictionary, or an empty dict if malformed."""
    if isinstance(value, dict):
        return dict(value)

    if not isinstance(value, str):
        return {}

    try:
        parsed = json.loads(value)
    except (TypeError, ValueError, RecursionError):
        return {}

    return dict(parsed) if isinstance(parsed, dict) else {}
