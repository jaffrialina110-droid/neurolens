import math

"""Pure expiry policy for the legacy Streamlit private-vault session."""

def private_session_expired(elapsed_seconds, timeout_seconds):
    """Fail closed on invalid clocks/configuration; expire at the exact boundary."""
    if (
        type(elapsed_seconds) not in (int, float)
        or isinstance(elapsed_seconds, bool)
        or type(timeout_seconds) not in (int, float)
        or isinstance(timeout_seconds, bool)
        or not math.isfinite(elapsed_seconds)
        or not math.isfinite(timeout_seconds)
        or elapsed_seconds < 0
        or timeout_seconds <= 0
    ):
        return True
    return elapsed_seconds >= timeout_seconds


def private_timeout_seconds(timeout_minutes):
    """Convert a configured timeout to seconds, rejecting unsafe values."""
    if (
        type(timeout_minutes) not in (int, float)
        or isinstance(timeout_minutes, bool)
        or not math.isfinite(timeout_minutes)
        or timeout_minutes <= 0
    ):
        return None
    seconds = timeout_minutes * 60
    if not math.isfinite(seconds) or seconds <= 0:
        return None
    return seconds


def valid_private_pin(value):
    """Accept only 6–12 ASCII decimal digits; reject non-string input safely."""
    return (
        type(value) is str
        and 6 <= len(value) <= 12
        and all("0" <= character <= "9" for character in value)
    )
