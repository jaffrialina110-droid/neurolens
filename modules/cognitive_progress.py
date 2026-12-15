"""Pure helpers for validating cognitive progress data."""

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
