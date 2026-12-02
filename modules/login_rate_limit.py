"""Persistent, privacy-conscious login throttling for the legacy SQLite app.

Only a SHA-256 digest of the normalized login identifier is stored. The
identifier itself is never written to the rate-limit table. All mutations use
BEGIN IMMEDIATE so concurrent failures cannot lose increments.
"""

import hashlib
import math
import sqlite3


DEFAULT_MAX_ATTEMPTS = 5
DEFAULT_LOCKOUT_SECONDS = 900


class LoginRateLimitError(RuntimeError):
    """Raised when login throttling state cannot be safely verified."""


def _identifier_digest(identifier):
    if (
        type(identifier) is not str
        or not identifier
        or len(identifier) > 254
        or identifier != identifier.strip()
    ):
        raise ValueError("A normalized login identifier is required.")
    normalized = identifier.lower()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _valid_policy(max_attempts, lockout_seconds):
    if type(max_attempts) is not int or not 1 <= max_attempts <= 100:
        raise ValueError("max_attempts must be an integer between 1 and 100.")
    if (
        type(lockout_seconds) not in (int, float)
        or not math.isfinite(lockout_seconds)
        or lockout_seconds <= 0
        or lockout_seconds > 86400
    ):
        raise ValueError("lockout_seconds must be positive and at most one day.")


def _valid_now(now):
    if type(now) not in (int, float) or not math.isfinite(now) or now < 0:
        raise ValueError("now must be a finite non-negative timestamp.")
    return float(now)


def _connection(connection_factory):
    if not callable(connection_factory):
        raise LoginRateLimitError("A trusted database connection factory is required.")
    try:
        connection = connection_factory()
        if not isinstance(connection, sqlite3.Connection):
            raise LoginRateLimitError("The database connection is invalid.")
        return connection
    except LoginRateLimitError:
        raise
    except Exception as exc:
        raise LoginRateLimitError("Login security state is unavailable.") from exc


def login_lockout_state(connection_factory, identifier, now):
    digest = _identifier_digest(identifier)
    now = _valid_now(now)
    connection = _connection(connection_factory)
    try:
        row = connection.execute(
            "SELECT failed_attempts, locked_until FROM login_rate_limits WHERE identifier_digest = ?",
            (digest,),
        ).fetchone()
        if row is None:
            return {"failed_attempts": 0, "locked_until": None, "locked": False}
        attempts, locked_until = row[0], row[1]
        if type(attempts) is not int or attempts < 0:
            raise LoginRateLimitError("Stored login security state is invalid.")
        if locked_until is not None and (
            type(locked_until) not in (int, float)
            or not math.isfinite(locked_until)
            or locked_until < 0
        ):
            raise LoginRateLimitError("Stored login security state is invalid.")
        locked = locked_until is not None and locked_until > now
        return {
            "failed_attempts": attempts,
            "locked_until": float(locked_until) if locked_until is not None else None,
            "locked": locked,
        }
    except LoginRateLimitError:
        raise
    except Exception as exc:
        raise LoginRateLimitError("Login security state is unavailable.") from exc
    finally:
        connection.close()


def record_login_failure(
    connection_factory,
    identifier,
    now,
    max_attempts=DEFAULT_MAX_ATTEMPTS,
    lockout_seconds=DEFAULT_LOCKOUT_SECONDS,
):
    digest = _identifier_digest(identifier)
    now = _valid_now(now)
    _valid_policy(max_attempts, lockout_seconds)
    connection = _connection(connection_factory)
    try:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            "SELECT failed_attempts, locked_until FROM login_rate_limits WHERE identifier_digest = ?",
            (digest,),
        ).fetchone()
        attempts, locked_until = (row[0], row[1]) if row else (0, None)
        if type(attempts) is not int or attempts < 0:
            raise LoginRateLimitError("Stored login security state is invalid.")
        if locked_until is not None and (
            type(locked_until) not in (int, float)
            or not math.isfinite(locked_until)
            or locked_until < 0
        ):
            raise LoginRateLimitError("Stored login security state is invalid.")

        if locked_until is not None and locked_until > now:
            connection.commit()
            return {
                "failed_attempts": attempts,
                "locked_until": float(locked_until),
                "locked": True,
            }

        if locked_until is not None and locked_until <= now:
            attempts = 0

        attempts += 1
        new_locked_until = now + lockout_seconds if attempts >= max_attempts else None
        connection.execute(
            """INSERT INTO login_rate_limits
               (identifier_digest, failed_attempts, locked_until, updated_at)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(identifier_digest) DO UPDATE SET
                   failed_attempts = excluded.failed_attempts,
                   locked_until = excluded.locked_until,
                   updated_at = excluded.updated_at""",
            (digest, attempts, new_locked_until, now),
        )
        connection.commit()
        return {
            "failed_attempts": attempts,
            "locked_until": new_locked_until,
            "locked": new_locked_until is not None,
        }
    except LoginRateLimitError:
        try:
            connection.rollback()
        except Exception:
            pass
        raise
    except Exception as exc:
        try:
            connection.rollback()
        except Exception:
            pass
        raise LoginRateLimitError("Login security state is unavailable.") from exc
    finally:
        connection.close()


def clear_login_failures(connection_factory, identifier):
    digest = _identifier_digest(identifier)
    connection = _connection(connection_factory)
    try:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute(
            "DELETE FROM login_rate_limits WHERE identifier_digest = ?",
            (digest,),
        )
        connection.commit()
        return True
    except Exception as exc:
        try:
            connection.rollback()
        except Exception:
            pass
        if isinstance(exc, LoginRateLimitError):
            raise
        raise LoginRateLimitError("Login security state is unavailable.") from exc
    finally:
        connection.close()
