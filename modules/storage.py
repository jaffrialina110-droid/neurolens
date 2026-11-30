
"""NeuroLens shared SQLite database foundation."""

import os
import sqlite3
from contextlib import contextmanager

DB_PATH = os.environ.get("NEUROLENS_DB", "neurolens.sqlite3")


def _rollback_quietly(connection):
    """Best-effort rollback that never masks the primary operation error."""
    try:
        connection.rollback()
    except Exception:
        pass


def _close_quietly(connection):
    """Best-effort close that never masks the primary operation result."""
    try:
        connection.close()
    except Exception:
        pass


@contextmanager
def get_connection():
    connection = sqlite3.connect(DB_PATH, timeout=30)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        yield connection
        connection.commit()
    except Exception:
        _rollback_quietly(connection)
        raise
    finally:
        _close_quietly(connection)


def init_db():
    with get_connection() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL COLLATE NOCASE UNIQUE,
            email TEXT NOT NULL COLLATE NOCASE UNIQUE,
            display_name TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS user_profiles (
            user_id INTEGER PRIMARY KEY,
            bio TEXT NOT NULL DEFAULT '',
            is_public INTEGER NOT NULL DEFAULT 1,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS comments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(post_id) REFERENCES posts(id) ON DELETE CASCADE,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS reactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            emoji TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(post_id, user_id),
            FOREIGN KEY(post_id) REFERENCES posts(id) ON DELETE CASCADE,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS journal_entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            title TEXT NOT NULL DEFAULT '',
            content TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS appointments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            appointment_type TEXT NOT NULL,
            preferred_date TEXT NOT NULL,
            preferred_time TEXT NOT NULL,
            purpose TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Pending',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS activity_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            activity_type TEXT NOT NULL,
            points INTEGER NOT NULL DEFAULT 0,
            details TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS research_notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            content TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        );
        """)


def log_activity(user_id, activity_type, points=0, details=""):
    user_id = _require_user_id(user_id)
    if (
        type(activity_type) is not str
        or not activity_type.strip()
        or type(points) is not int
        or type(details) is not str
    ):
        raise ValueError("Activity fields must use valid built-in scalar types.")
    with get_connection() as conn:
        conn.execute(
            """INSERT INTO activity_log
               (user_id, activity_type, points, details)
               VALUES (?, ?, ?, ?)""",
            (user_id, activity_type, points, details),
        )


def get_user_by_id(user_id):
    user_id = _require_user_id(user_id)
    with get_connection() as conn:
        return conn.execute(
            """SELECT id, username, email, display_name, created_at
               FROM users WHERE id = ?""",
            (user_id,),
        ).fetchone()

def _require_user_id(user_id):
    """Reject ambiguous IDs before applying a user-scoped data query."""
    if type(user_id) is not int or user_id <= 0:
        raise ValueError("A positive authenticated Phase 1 user ID is required.")
    return user_id


def get_posts_for_user(user_id):
    """Return only posts owned by the supplied authenticated Phase 1 user ID."""
    user_id = _require_user_id(user_id)
    with get_connection() as conn:
        return conn.execute(
            """SELECT id, user_id, content, created_at
               FROM posts WHERE user_id = ? ORDER BY id""",
            (user_id,),
        ).fetchall()


def get_activity_for_user(user_id):
    """Return only activity rows owned by the supplied authenticated Phase 1 user ID."""
    user_id = _require_user_id(user_id)
    with get_connection() as conn:
        return conn.execute(
            """SELECT id, user_id, activity_type, points, details, created_at
               FROM activity_log WHERE user_id = ? ORDER BY id""",
            (user_id,),
        ).fetchall()



def get_profile_for_user(user_id):
    """Return the profile belonging only to the supplied Phase 1 user ID."""
    user_id = _require_user_id(user_id)
    with get_connection() as conn:
        return conn.execute(
            """SELECT user_id, bio, is_public
               FROM user_profiles WHERE user_id = ?""",
            (user_id,),
        ).fetchone()


def get_comments_for_user(user_id):
    """Return comments authored only by the supplied Phase 1 user ID."""
    user_id = _require_user_id(user_id)
    with get_connection() as conn:
        return conn.execute(
            """SELECT id, post_id, user_id, content, created_at
               FROM comments WHERE user_id = ? ORDER BY id""",
            (user_id,),
        ).fetchall()


def get_reactions_for_user(user_id):
    """Return reactions created only by the supplied Phase 1 user ID."""
    user_id = _require_user_id(user_id)
    with get_connection() as conn:
        return conn.execute(
            """SELECT id, post_id, user_id, emoji, created_at
               FROM reactions WHERE user_id = ? ORDER BY id""",
            (user_id,),
        ).fetchall()


def get_appointments_for_user(user_id):
    """Return appointment requests belonging only to the supplied user ID."""
    user_id = _require_user_id(user_id)
    with get_connection() as conn:
        return conn.execute(
            """SELECT id, user_id, appointment_type, preferred_date,
                      preferred_time, purpose, status, created_at
               FROM appointments WHERE user_id = ? ORDER BY id""",
            (user_id,),
        ).fetchall()


def get_research_notes_for_user(user_id):
    """Return research notes belonging only to the supplied user ID."""
    user_id = _require_user_id(user_id)
    with get_connection() as conn:
        return conn.execute(
            """SELECT id, user_id, title, content, created_at
               FROM research_notes WHERE user_id = ? ORDER BY id""",
            (user_id,),
        ).fetchall()


def _require_record_id(record_id):
    """Reject invalid row IDs before an owner-scoped mutation."""
    if type(record_id) is not int or record_id <= 0:
        raise ValueError("A positive record ID is required.")
    return record_id


def update_profile_for_user(user_id, bio, is_public):
    user_id = _require_user_id(user_id)
    if not type(bio) is str or not type(is_public) is bool:
        raise ValueError("Profile bio must be text and is_public must be boolean.")
    with get_connection() as conn:
        result = conn.execute(
            "UPDATE user_profiles SET bio = ?, is_public = ? WHERE user_id = ?",
            (bio, int(is_public), user_id),
        )
        return result.rowcount == 1


def update_post_for_user(user_id, post_id, content):
    user_id = _require_user_id(user_id)
    post_id = _require_record_id(post_id)
    if not type(content) is str or not content.strip():
        raise ValueError("Post content must be non-empty text.")
    with get_connection() as conn:
        result = conn.execute(
            "UPDATE posts SET content = ? WHERE id = ? AND user_id = ?",
            (content, post_id, user_id),
        )
        return result.rowcount == 1


def delete_post_for_user(user_id, post_id):
    user_id = _require_user_id(user_id)
    post_id = _require_record_id(post_id)
    with get_connection() as conn:
        result = conn.execute(
            "DELETE FROM posts WHERE id = ? AND user_id = ?",
            (post_id, user_id),
        )
        return result.rowcount == 1


def update_comment_for_user(user_id, comment_id, content):
    user_id = _require_user_id(user_id)
    comment_id = _require_record_id(comment_id)
    if not type(content) is str or not content.strip():
        raise ValueError("Comment content must be non-empty text.")
    with get_connection() as conn:
        result = conn.execute(
            "UPDATE comments SET content = ? WHERE id = ? AND user_id = ?",
            (content, comment_id, user_id),
        )
        return result.rowcount == 1


def delete_comment_for_user(user_id, comment_id):
    user_id = _require_user_id(user_id)
    comment_id = _require_record_id(comment_id)
    with get_connection() as conn:
        result = conn.execute(
            "DELETE FROM comments WHERE id = ? AND user_id = ?",
            (comment_id, user_id),
        )
        return result.rowcount == 1


def update_reaction_for_user(user_id, reaction_id, emoji):
    user_id = _require_user_id(user_id)
    reaction_id = _require_record_id(reaction_id)
    if not type(emoji) is str or not emoji.strip():
        raise ValueError("Reaction emoji must be non-empty text.")
    with get_connection() as conn:
        result = conn.execute(
            "UPDATE reactions SET emoji = ? WHERE id = ? AND user_id = ?",
            (emoji, reaction_id, user_id),
        )
        return result.rowcount == 1


def delete_reaction_for_user(user_id, reaction_id):
    user_id = _require_user_id(user_id)
    reaction_id = _require_record_id(reaction_id)
    with get_connection() as conn:
        result = conn.execute(
            "DELETE FROM reactions WHERE id = ? AND user_id = ?",
            (reaction_id, user_id),
        )
        return result.rowcount == 1


def update_appointment_for_user(user_id, appointment_id, appointment_type,
                                preferred_date, preferred_time, purpose):
    user_id = _require_user_id(user_id)
    appointment_id = _require_record_id(appointment_id)
    values = (appointment_type, preferred_date, preferred_time, purpose)
    if any(not type(value) is str or not value.strip() for value in values):
        raise ValueError("Appointment fields must be non-empty text.")
    with get_connection() as conn:
        result = conn.execute(
            """UPDATE appointments
               SET appointment_type = ?, preferred_date = ?,
                   preferred_time = ?, purpose = ?
               WHERE id = ? AND user_id = ? AND status = 'Pending'""",
            (*values, appointment_id, user_id),
        )
        return result.rowcount == 1


def delete_appointment_for_user(user_id, appointment_id):
    user_id = _require_user_id(user_id)
    appointment_id = _require_record_id(appointment_id)
    with get_connection() as conn:
        result = conn.execute(
            "DELETE FROM appointments WHERE id = ? AND user_id = ? AND status = 'Pending'",
            (appointment_id, user_id),
        )
        return result.rowcount == 1


def update_research_note_for_user(user_id, note_id, title, content):
    user_id = _require_user_id(user_id)
    note_id = _require_record_id(note_id)
    if not type(title) is str or not title.strip() or not type(content) is str:
        raise ValueError("Research note title must be non-empty text and content must be text.")
    with get_connection() as conn:
        result = conn.execute(
            "UPDATE research_notes SET title = ?, content = ? WHERE id = ? AND user_id = ?",
            (title, content, note_id, user_id),
        )
        return result.rowcount == 1


def delete_research_note_for_user(user_id, note_id):
    user_id = _require_user_id(user_id)
    note_id = _require_record_id(note_id)
    with get_connection() as conn:
        result = conn.execute(
            "DELETE FROM research_notes WHERE id = ? AND user_id = ?",
            (note_id, user_id),
        )
        return result.rowcount == 1
