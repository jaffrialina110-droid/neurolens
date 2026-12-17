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


from datetime import datetime, timedelta


def record_private_pin_failure(current_attempts, now, threshold=5, lockout_seconds=300):
    """Return updated in-memory failure count and lock expiry, if threshold reached."""
    if (
        type(current_attempts) is not int
        or current_attempts < 0
        or type(threshold) is not int
        or threshold < 1
        or type(lockout_seconds) is not int
        or lockout_seconds < 1
        or not isinstance(now, datetime)
    ):
        raise ValueError("Invalid private-vault lockout state")
    attempts = current_attempts + 1
    lock_until = now + timedelta(seconds=lockout_seconds) if attempts >= threshold else None
    return attempts, lock_until


def private_lockout_active(now, lock_until):
    """Check lockout state; malformed timestamps fail closed."""
    if not isinstance(now, datetime):
        return True
    if lock_until is None:
        return False
    if not isinstance(lock_until, datetime):
        return True
    return now < lock_until


def valid_private_recovery_code(value):
    """Accept bounded, printable recovery-code text without whitespace."""
    return (
        type(value) is str
        and 1 <= len(value) <= 256
        and value.isprintable()
        and not any(character.isspace() for character in value)
    )
