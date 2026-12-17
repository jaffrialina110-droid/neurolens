"""SQLite attempt-state adapter for legacy NeuroLens string account IDs.

This is an isolated adapter. It requires an explicitly injected trusted
connection factory and never initializes a database automatically. It is not
wired into the legacy Streamlit vault until a separate staging database and
deployment configuration are approved and tested.
"""

import sqlite3
import time

from modules.private_lock import (
    DEFAULT_LOCKOUT_SECONDS,
    DEFAULT_MAX_ATTEMPTS,
    PrivateLockError,
    _calculate_lockout_deadline,
    _validate_timestamp,
    verify_pin,
)


class LegacyPrivateLockStoreError(RuntimeError):
    """Raised when legacy account attempt storage cannot be used safely."""


def _validate_legacy_user_id(user_id):
    if (
        type(user_id) is not str
        or not user_id
        or user_id != user_id.strip()
        or len(user_id) > 128
        or not user_id.isprintable()
    ):
        raise PrivateLockError("A valid canonical legacy account ID is required.")
    return user_id


def _read_state(row):
    if row is None:
        return 0, 0.0
    if type(row) is not tuple or len(row) != 2:
        raise LegacyPrivateLockStoreError("Stored attempt state is malformed.")
    failures, locked_until = row
    if type(failures) is not int or failures < 0:
        raise LegacyPrivateLockStoreError("Stored attempt counter is invalid.")
    try:
        locked_until = _validate_timestamp(locked_until)
    except PrivateLockError as exc:
        raise LegacyPrivateLockStoreError("Stored lockout deadline is invalid.") from exc
    return failures, locked_until


class SqliteLegacyPrivateLockAttemptStore:
    """Persist attempts under the app's canonical string user ID.

    The injected factory must open a trusted server-side database. It must not
    use a client-provided path or identifier. Each attempt is serialized with
    BEGIN IMMEDIATE; PIN verification and counter update happen atomically.
    """

    def __init__(self, connection_factory):
        if not callable(connection_factory):
            raise LegacyPrivateLockStoreError("A trusted connection factory is required.")
        self._connection_factory = connection_factory

    def _connect(self):
        try:
            connection = self._connection_factory()
        except Exception as exc:
            raise LegacyPrivateLockStoreError("Could not open trusted attempt storage.") from exc
        if type(connection) is not sqlite3.Connection:
            try:
                connection.close()
            except Exception:
                pass
            raise LegacyPrivateLockStoreError("Connection factory must return a SQLite connection.")
        try:
            connection.execute("SELECT 1")
        except Exception as exc:
            connection.close()
            raise LegacyPrivateLockStoreError("Attempt storage connection is unusable.") from exc
        return connection

    def initialize_schema(self):
        connection = self._connect()
        try:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS legacy_private_lock_attempts (
                    user_id TEXT PRIMARY KEY,
                    failed_attempts INTEGER NOT NULL DEFAULT 0
                        CHECK (failed_attempts >= 0),
                    locked_until REAL NOT NULL DEFAULT 0
                        CHECK (locked_until >= 0)
                )
                """
            )
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def get_state(self, user_id):
        user_id = _validate_legacy_user_id(user_id)
        connection = self._connect()
        try:
            row = connection.execute(
                "SELECT failed_attempts, locked_until "
                "FROM legacy_private_lock_attempts WHERE user_id = ?",
                (user_id,),
            ).fetchone()
            failures, locked_until = _read_state(row)
            return {"failed_attempts": failures, "locked_until": locked_until}
        finally:
            connection.close()

    def verify_legacy_and_record_attempt(
        self, user_id, pin, pin_salt_hex, expected_pin_hash, verifier, *,
        now=None, max_attempts=DEFAULT_MAX_ATTEMPTS,
        lockout_seconds=DEFAULT_LOCKOUT_SECONDS,
    ):
        """Atomically verify the legacy app's split salt/hash representation.

        verifier must be a trusted server-side callable equivalent to
        legacy verify_secret(pin, salt_hex, expected_hash). It runs inside
        the same BEGIN IMMEDIATE transaction as the counter update.
        """
        user_id = _validate_legacy_user_id(user_id)
        if not callable(verifier):
            raise PrivateLockError("A trusted PIN verifier is required.")
        if type(pin_salt_hex) is not str or not pin_salt_hex:
            raise PrivateLockError("Stored PIN salt is invalid.")
        if type(expected_pin_hash) is not str or not expected_pin_hash:
            raise PrivateLockError("Stored PIN verifier is invalid.")
        if type(max_attempts) is not int or max_attempts < 1:
            raise PrivateLockError("max_attempts must be a positive integer.")
        if type(lockout_seconds) is not int or lockout_seconds < 1:
            raise PrivateLockError("lockout_seconds must be a positive integer.")
        current = time.time() if now is None else _validate_timestamp(now)
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT failed_attempts, locked_until "
                "FROM legacy_private_lock_attempts WHERE user_id = ?",
                (user_id,),
            ).fetchone()
            failures, locked_until = _read_state(row)
            if current < locked_until:
                result = {
                    "verified": False, "locked": True,
                    "failed_attempts": failures, "locked_until": locked_until,
                }
            else:
                try:
                    verified = verifier(pin, pin_salt_hex, expected_pin_hash)
                except Exception as exc:
                    raise LegacyPrivateLockStoreError(
                        "Trusted PIN verification failed."
                    ) from exc
                if type(verified) is not bool:
                    raise LegacyPrivateLockStoreError(
                        "Trusted PIN verifier returned an invalid result."
                    )
                if verified:
                    failures, locked_until = 0, 0.0
                else:
                    failures += 1
                    locked_until = (
                        _calculate_lockout_deadline(current, lockout_seconds)
                        if failures >= max_attempts else 0.0
                    )
                connection.execute(
                    """
                    INSERT INTO legacy_private_lock_attempts
                        (user_id, failed_attempts, locked_until)
                    VALUES (?, ?, ?)
                    ON CONFLICT(user_id) DO UPDATE SET
                        failed_attempts = excluded.failed_attempts,
                        locked_until = excluded.locked_until
                    """,
                    (user_id, failures, locked_until),
                )
                result = {
                    "verified": verified, "locked": current < locked_until,
                    "failed_attempts": failures, "locked_until": locked_until,
                }
            connection.commit()
            return result
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def verify_and_record_attempt(
        self, user_id, pin, encoded_hash, *, now=None,
        max_attempts=DEFAULT_MAX_ATTEMPTS,
        lockout_seconds=DEFAULT_LOCKOUT_SECONDS,
    ):
        user_id = _validate_legacy_user_id(user_id)
        if type(max_attempts) is not int or max_attempts < 1:
            raise PrivateLockError("max_attempts must be a positive integer.")
        if type(lockout_seconds) is not int or lockout_seconds < 1:
            raise PrivateLockError("lockout_seconds must be a positive integer.")
        current = time.time() if now is None else _validate_timestamp(now)
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT failed_attempts, locked_until "
                "FROM legacy_private_lock_attempts WHERE user_id = ?",
                (user_id,),
            ).fetchone()
            failures, locked_until = _read_state(row)
            if current < locked_until:
                result = {
                    "verified": False, "locked": True,
                    "failed_attempts": failures, "locked_until": locked_until,
                }
            else:
                verified = verify_pin(pin, encoded_hash)
                if verified:
                    failures, locked_until = 0, 0.0
                else:
                    failures += 1
                    locked_until = (
                        _calculate_lockout_deadline(current, lockout_seconds)
                        if failures >= max_attempts else 0.0
                    )
                connection.execute(
                    """
                    INSERT INTO legacy_private_lock_attempts
                        (user_id, failed_attempts, locked_until)
                    VALUES (?, ?, ?)
                    ON CONFLICT(user_id) DO UPDATE SET
                        failed_attempts = excluded.failed_attempts,
                        locked_until = excluded.locked_until
                    """,
                    (user_id, failures, locked_until),
                )
                result = {
                    "verified": verified, "locked": current < locked_until,
                    "failed_attempts": failures, "locked_until": locked_until,
                }
            connection.commit()
            return result
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()
