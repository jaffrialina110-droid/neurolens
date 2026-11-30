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
