"""Per-account NeuroLens language preference helpers.

Only the two supported UI language labels are accepted. This module stores
preferences against the authenticated legacy account ID and does not perform
authentication itself; callers must pass a trusted server-side user ID.
"""

from datetime import datetime, timezone
import sqlite3

SUPPORTED_LANGUAGES = ("Roman English", "English")
DEFAULT_LANGUAGE = "English"


def _valid_user_id(user_id):
    return (
        type(user_id) is str
        and bool(user_id)
        and user_id == user_id.strip()
        and len(user_id) <= 128
    )


def normalize_language(language):
    """Return an allowed language or the safe English default."""
    if type(language) is str and language in SUPPORTED_LANGUAGES:
        return language
    return DEFAULT_LANGUAGE


def get_language_preference(user_id, connection_factory):
    """Read a user's preference; fail closed to English on invalid/missing data."""
    if not _valid_user_id(user_id) or not callable(connection_factory):
        return DEFAULT_LANGUAGE

    connection = None
    try:
        connection = connection_factory()
        row = connection.execute(
            "SELECT language FROM user_settings WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        if row is None:
            return DEFAULT_LANGUAGE
        return normalize_language(row[0])
    except (sqlite3.Error, TypeError, ValueError):
        return DEFAULT_LANGUAGE
    finally:
        if connection is not None:
            try:
                connection.close()
            except Exception:
                pass


def save_language_preference(user_id, language, connection_factory):
    """Persist an allowed language for the trusted account; return success."""
    if (
        not _valid_user_id(user_id)
        or type(language) is not str
        or language not in SUPPORTED_LANGUAGES
        or not callable(connection_factory)
    ):
        return False

    connection = None
    try:
        connection = connection_factory()
        connection.execute(
            """
            INSERT INTO user_settings (user_id, language, created_at)
            VALUES (?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET language = excluded.language
            """,
            (user_id, language, datetime.now(timezone.utc).isoformat()),
        )
        connection.commit()
        return True
    except (sqlite3.Error, TypeError, ValueError):
        if connection is not None:
            try:
                connection.rollback()
            except Exception:
                pass
        return False
    finally:
        if connection is not None:
            try:
                connection.close()
            except Exception:
                pass
