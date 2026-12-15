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
