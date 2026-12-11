"""Isolated friend-graph storage for the legacy NeuroLens account schema.

This module is not wired into app.py or the active navigation. Every operation
requires a server-created AuthenticatedLegacyContext and a caller-supplied
connection to the legacy database. Never pass a browser/session-supplied ID.
"""

import sqlite3
import uuid
from contextlib import contextmanager

from modules.authenticated_context import is_verified_authenticated_context


class FriendStoreError(ValueError):
    """Raised when a friend-graph operation is invalid or not authorized."""


def _actor_id(context):
    if not is_verified_authenticated_context(context):
        raise FriendStoreError("A verified legacy account context is required.")
    if (
        context.identity_source != "legacy_app"
        or type(context.legacy_user_id) is not str
        or not context.legacy_user_id.strip()
        or context.legacy_user_id != context.legacy_user_id.strip()
    ):
        raise FriendStoreError("The authenticated account context is invalid.")
    return context.legacy_user_id


def _require_existing_user(connection, user_id):
    row = connection.execute(
        "SELECT id FROM users WHERE id = ? AND active = 1",
        (user_id,),
    ).fetchone()
    if row is None:
        raise FriendStoreError("The requested account is unavailable.")


@contextmanager
def _write_transaction(connection):
    if connection.in_transaction:
        raise FriendStoreError("Friend operations require a clean transaction.")
    connection.execute("BEGIN IMMEDIATE")
    try:
        yield
        connection.commit()
    except Exception:
        connection.rollback()
        raise


def init_friend_schema(connection):
    """Create friend tables against the existing TEXT users.id schema."""
    connection.execute("PRAGMA foreign_keys = ON")
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS friend_request_preferences (
            user_id TEXT PRIMARY KEY,
            allow_requests INTEGER NOT NULL DEFAULT 1
                CHECK (allow_requests IN (0, 1)),
            discoverable INTEGER NOT NULL DEFAULT 0
                CHECK (discoverable IN (0, 1)),
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS friend_requests (
            id TEXT PRIMARY KEY,
            requester_id TEXT NOT NULL,
            recipient_id TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending'
                CHECK (status IN ('pending', 'accepted', 'declined', 'cancelled')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            CHECK (requester_id <> recipient_id),
            FOREIGN KEY(requester_id) REFERENCES users(id) ON DELETE CASCADE,
            FOREIGN KEY(recipient_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE UNIQUE INDEX IF NOT EXISTS uq_friend_request_pending_direction
            ON friend_requests(requester_id, recipient_id)
            WHERE status = 'pending';

        CREATE INDEX IF NOT EXISTS ix_friend_requests_decline_cooldown
            ON friend_requests(requester_id, recipient_id, status, updated_at);

        CREATE TABLE IF NOT EXISTS friend_discovery_search_events (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            searched_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS ix_friend_discovery_search_events_recent
            ON friend_discovery_search_events(user_id, searched_at);

        CREATE TABLE IF NOT EXISTS friend_request_events (
            id TEXT PRIMARY KEY,
            requester_id TEXT NOT NULL,
            recipient_id TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(requester_id) REFERENCES users(id) ON DELETE CASCADE,
            FOREIGN KEY(recipient_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS ix_friend_request_events_recent
            ON friend_request_events(requester_id, created_at);

        CREATE INDEX IF NOT EXISTS ix_friend_request_events_recipient_recent
            ON friend_request_events(recipient_id, created_at);

        CREATE TABLE IF NOT EXISTS friend_reports (
            id TEXT PRIMARY KEY,
            reporter_id TEXT NOT NULL,
            reported_id TEXT NOT NULL,
            category TEXT NOT NULL
                CHECK (category IN ('spam', 'harassment', 'impersonation', 'inappropriate_content', 'other')),
            details TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'pending'
                CHECK (status IN ('pending', 'reviewed', 'dismissed', 'actioned')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            CHECK (reporter_id <> reported_id),
            FOREIGN KEY(reporter_id) REFERENCES users(id) ON DELETE CASCADE,
            FOREIGN KEY(reported_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS ix_friend_reports_status_created
            ON friend_reports(status, created_at, id);

        CREATE TABLE IF NOT EXISTS friend_report_moderation_events (
            id TEXT PRIMARY KEY,
            report_id TEXT NOT NULL,
            moderator_id TEXT NOT NULL,
            decision TEXT NOT NULL
                CHECK (decision IN ('reviewed', 'dismissed', 'actioned')),
            moderator_note TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(moderator_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS ix_friend_report_moderation_events_report
            ON friend_report_moderation_events(report_id, created_at);

        CREATE TRIGGER IF NOT EXISTS trg_friend_report_moderation_events_no_update
        BEFORE UPDATE ON friend_report_moderation_events
        BEGIN
            SELECT RAISE(ABORT, 'NeuroSocial moderation audit events are append-only');
        END;

        CREATE TRIGGER IF NOT EXISTS trg_friend_report_moderation_events_no_delete
        BEFORE DELETE ON friend_report_moderation_events
        BEGIN
            SELECT RAISE(ABORT, 'NeuroSocial moderation audit events are append-only');
        END;

        CREATE TABLE IF NOT EXISTS friend_report_appeals (
            id TEXT PRIMARY KEY,
            report_id TEXT NOT NULL,
            appellant_id TEXT NOT NULL,
            appeal_details TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending'
                CHECK (status IN ('pending', 'accepted', 'rejected')),
            reviewer_id TEXT,
            reviewer_note TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            reviewed_at TEXT,
            UNIQUE(report_id, appellant_id),
            FOREIGN KEY(report_id) REFERENCES friend_reports(id) ON DELETE CASCADE,
            FOREIGN KEY(appellant_id) REFERENCES users(id) ON DELETE CASCADE,
            FOREIGN KEY(reviewer_id) REFERENCES users(id) ON DELETE SET NULL
        );

        CREATE INDEX IF NOT EXISTS ix_friend_report_appeals_status_created
            ON friend_report_appeals(status, created_at);

        CREATE TABLE IF NOT EXISTS friend_report_appeal_events (
            id TEXT PRIMARY KEY,
            appeal_id TEXT NOT NULL,
            report_id TEXT NOT NULL,
            reviewer_id TEXT NOT NULL,
            decision TEXT NOT NULL
                CHECK (decision IN ('accepted', 'rejected')),
            reviewer_note TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE INDEX IF NOT EXISTS ix_friend_report_appeal_events_appeal
            ON friend_report_appeal_events(appeal_id, created_at);

        CREATE TRIGGER IF NOT EXISTS trg_friend_report_appeal_events_no_update
        BEFORE UPDATE ON friend_report_appeal_events
        BEGIN
            SELECT RAISE(ABORT, 'NeuroSocial appeal audit events are append-only');
        END;

        CREATE TRIGGER IF NOT EXISTS trg_friend_report_appeal_events_no_delete
        BEFORE DELETE ON friend_report_appeal_events
        BEGIN
            SELECT RAISE(ABORT, 'NeuroSocial appeal audit events are append-only');
        END;

        CREATE TABLE IF NOT EXISTS friendships (
            user_low_id TEXT NOT NULL,
            user_high_id TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY(user_low_id, user_high_id),
            CHECK (user_low_id < user_high_id),
            FOREIGN KEY(user_low_id) REFERENCES users(id) ON DELETE CASCADE,
            FOREIGN KEY(user_high_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS friend_blocks (
            blocker_id TEXT NOT NULL,
            blocked_id TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY(blocker_id, blocked_id),
            CHECK (blocker_id <> blocked_id),
            FOREIGN KEY(blocker_id) REFERENCES users(id) ON DELETE CASCADE,
            FOREIGN KEY(blocked_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS friend_mutes (
            muter_id TEXT NOT NULL,
            muted_id TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY(muter_id, muted_id),
            CHECK (muter_id <> muted_id),
            FOREIGN KEY(muter_id) REFERENCES users(id) ON DELETE CASCADE,
            FOREIGN KEY(muted_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS ix_friend_mutes_muted
            ON friend_mutes(muted_id, muter_id);
        """
    )

    # Backward-compatible local schema step for an existing isolated staging DB.
    preference_columns = {
        row[1] for row in connection.execute(
            "PRAGMA table_info(friend_request_preferences)"
        ).fetchall()
    }
    if "discoverable" not in preference_columns:
        connection.execute(
            """
            ALTER TABLE friend_request_preferences
            ADD COLUMN discoverable INTEGER NOT NULL DEFAULT 0
                CHECK (discoverable IN (0, 1))
            """
        )


def set_request_preference(connection, context, allow_requests):
    actor = _actor_id(context)
    if type(allow_requests) is not bool:
        raise FriendStoreError("Request preference must be a boolean.")
    with _write_transaction(connection):
        _require_existing_user(connection, actor)
        connection.execute(
            """
            INSERT INTO friend_request_preferences(user_id, allow_requests)
            VALUES (?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                allow_requests = excluded.allow_requests,
                updated_at = CURRENT_TIMESTAMP
            """,
            (actor, int(allow_requests)),
        )
    return allow_requests



def set_discovery_preference(connection, context, discoverable):
    actor = _actor_id(context)
    if type(discoverable) is not bool:
        raise FriendStoreError("Discovery preference must be a boolean.")
    with _write_transaction(connection):
        _require_existing_user(connection, actor)
        connection.execute(
            """
            INSERT INTO friend_request_preferences(user_id, discoverable)
            VALUES (?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                discoverable = excluded.discoverable,
                updated_at = CURRENT_TIMESTAMP
            """,
            (actor, int(discoverable)),
        )
    return discoverable


def get_discovery_preference(connection, context):
    actor = _actor_id(context)
    _require_existing_user(connection, actor)
    row = connection.execute(
        "SELECT discoverable FROM friend_request_preferences WHERE user_id = ?",
        (actor,),
    ).fetchone()
    return False if row is None else bool(row[0])


def search_friend_candidates(connection, context, query, limit=10):
    actor = _actor_id(context)
    if type(query) is not str or len(query.strip()) < 2 or len(query.strip()) > 64:
        raise FriendStoreError("Enter at least two and no more than 64 search characters.")
    if type(limit) is not int or limit < 1 or limit > 20:
        raise FriendStoreError("Search limit is outside the allowed range.")
    # Record searches transactionally so parallel requests cannot bypass the
    # per-account limit. Old events are retained for one hour only.
    with _write_transaction(connection):
        _require_existing_user(connection, actor)
        recent_searches = connection.execute(
            """
            SELECT COUNT(*) FROM friend_discovery_search_events
            WHERE user_id = ?
              AND searched_at >= datetime('now', '-1 hour')
            """,
            (actor,),
        ).fetchone()[0]
        if recent_searches >= 60:
            raise FriendStoreError("Friend search limit reached. Try again later.")
        connection.execute(
            "INSERT INTO friend_discovery_search_events(id, user_id) VALUES (?, ?)",
            (uuid.uuid4().hex, actor),
        )
        # Treat SQL LIKE metacharacters as literal search text so a query such
        # as "%%" cannot enumerate every opted-in account.
        escaped_query = (
            query.strip()
            .replace("\\", "\\\\")
            .replace("%", "\\%")
            .replace("_", "\\_")
        )
        pattern = "%" + escaped_query + "%"
        return connection.execute(
            """
            SELECT u.id, u.username, u.display_name
            FROM users AS u
            JOIN friend_request_preferences AS p ON p.user_id = u.id
            WHERE u.active = 1
              AND u.id <> ?
              AND p.discoverable = 1
              AND p.allow_requests = 1
              AND (u.username LIKE ? ESCAPE '\\' COLLATE NOCASE
                   OR u.display_name LIKE ? ESCAPE '\\' COLLATE NOCASE)
              AND NOT EXISTS (
                  SELECT 1 FROM friend_blocks AS b
                  WHERE (b.blocker_id = ? AND b.blocked_id = u.id)
                     OR (b.blocker_id = u.id AND b.blocked_id = ?)
              )
              AND NOT EXISTS (
                  SELECT 1 FROM friend_mutes AS m
                  WHERE (m.muter_id = ? AND m.muted_id = u.id)
                     OR (m.muter_id = u.id AND m.muted_id = ?)
              )
              AND NOT EXISTS (
                  SELECT 1 FROM friendships AS f
                  WHERE (f.user_low_id = ? AND f.user_high_id = u.id)
                     OR (f.user_high_id = ? AND f.user_low_id = u.id)
              )
              AND NOT EXISTS (
                  SELECT 1 FROM friend_requests AS r
                  WHERE r.status = 'pending'
                    AND ((r.requester_id = ? AND r.recipient_id = u.id)
                      OR (r.requester_id = u.id AND r.recipient_id = ?))
              )
            ORDER BY u.display_name COLLATE NOCASE, u.id
            LIMIT ?
            """,
            (
                actor, pattern, pattern, actor, actor, actor, actor, actor, actor, actor, actor, limit,
            ),
        ).fetchall()


def get_request_preference(connection, context):
    actor = _actor_id(context)
    _require_existing_user(connection, actor)
    row = connection.execute(
        "SELECT allow_requests FROM friend_request_preferences WHERE user_id = ?",
        (actor,),
    ).fetchone()
    return True if row is None else bool(row[0])


def _blocked_either_way(connection, first, second):
    return connection.execute(
        """
        SELECT 1 FROM friend_blocks
        WHERE (blocker_id = ? AND blocked_id = ?)
           OR (blocker_id = ? AND blocked_id = ?)
        LIMIT 1
        """,
        (first, second, second, first),
    ).fetchone() is not None


def _friend_pair(first, second):
    return (first, second) if first < second else (second, first)


def send_friend_request(connection, context, recipient_id, request_id):
    actor = _actor_id(context)
    if type(recipient_id) is not str or not recipient_id.strip() or recipient_id != recipient_id.strip():
        raise FriendStoreError("A valid recipient account is required.")
    if type(request_id) is not str or not request_id.strip() or len(request_id) > 128:
        raise FriendStoreError("A valid request identifier is required.")
    if recipient_id == actor:
        raise FriendStoreError("You cannot send a friend request to yourself.")

    try:
        with _write_transaction(connection):
            _require_existing_user(connection, actor)
            _require_existing_user(connection, recipient_id)
            recent_requests = connection.execute(
                """
                SELECT COUNT(*) FROM friend_request_events
                WHERE requester_id = ?
                  AND created_at >= datetime('now', '-1 day')
                """,
                (actor,),
            ).fetchone()[0]
            if recent_requests >= 20:
                raise FriendStoreError("Daily friend request limit reached.")
            recently_declined = connection.execute(
                """
                SELECT 1 FROM friend_requests
                WHERE requester_id = ?
                  AND recipient_id = ?
                  AND status = 'declined'
                  AND updated_at >= datetime('now', '-7 days')
                LIMIT 1
                """,
                (actor, recipient_id),
            ).fetchone()
            if recently_declined is not None:
                raise FriendStoreError(
                    "This request was recently declined. Wait seven days before sending another."
                )
            recent_incoming = connection.execute(
                """
                SELECT COUNT(*) FROM friend_request_events
                WHERE recipient_id = ?
                  AND created_at >= datetime('now', '-1 day')
                """,
                (recipient_id,),
            ).fetchone()[0]
            if recent_incoming >= 30:
                raise FriendStoreError("This account has reached its daily incoming friend request limit.")
            if _blocked_either_way(connection, actor, recipient_id):
                raise FriendStoreError("This friend request is not available.")
            muted_relationship = connection.execute(
                """
                SELECT 1 FROM friend_mutes
                WHERE (muter_id = ? AND muted_id = ?)
                   OR (muter_id = ? AND muted_id = ?)
                LIMIT 1
                """,
                (actor, recipient_id, recipient_id, actor),
            ).fetchone()
            if muted_relationship is not None:
                raise FriendStoreError("This friend request is not available.")
            pair = _friend_pair(actor, recipient_id)
            if connection.execute(
                "SELECT 1 FROM friendships WHERE user_low_id = ? AND user_high_id = ?",
                pair,
            ).fetchone():
                raise FriendStoreError("These accounts are already friends.")
            pending_request = connection.execute(
                """
                SELECT 1 FROM friend_requests
                WHERE status = 'pending'
                  AND ((requester_id = ? AND recipient_id = ?)
                    OR (requester_id = ? AND recipient_id = ?))
                LIMIT 1
                """,
                (actor, recipient_id, recipient_id, actor),
            ).fetchone()
            if pending_request is not None:
                raise FriendStoreError("A friend request is already pending between these accounts.")
            preference = connection.execute(
                "SELECT allow_requests FROM friend_request_preferences WHERE user_id = ?",
                (recipient_id,),
            ).fetchone()
            if preference is not None and preference[0] == 0:
                raise FriendStoreError("This account is not accepting friend requests.")
            connection.execute(
                """
                INSERT INTO friend_requests(id, requester_id, recipient_id)
                VALUES (?, ?, ?)
                """,
                (request_id, actor, recipient_id),
            )
            connection.execute(
                """
                INSERT INTO friend_request_events(id, requester_id, recipient_id)
                VALUES (?, ?, ?)
                """,
                (request_id, actor, recipient_id),
            )
    except sqlite3.IntegrityError as exc:
        raise FriendStoreError("A matching pending request already exists.") from exc
    return request_id


def accept_friend_request(connection, context, request_id):
    actor = _actor_id(context)
    if type(request_id) is not str or not request_id.strip():
        raise FriendStoreError("A valid request identifier is required.")
    with _write_transaction(connection):
        _require_existing_user(connection, actor)
        row = connection.execute(
            """
            SELECT requester_id, recipient_id FROM friend_requests
            WHERE id = ? AND status = 'pending'
            """,
            (request_id,),
        ).fetchone()
        if row is None or row[1] != actor:
            raise FriendStoreError("This incoming request is unavailable.")
        requester = row[0]
        # A request must not create a friendship with an account that has
        # since been deactivated while the request was pending.
        _require_existing_user(connection, requester)
        if _blocked_either_way(connection, actor, requester):
            raise FriendStoreError("This friend request is not available.")
        low, high = _friend_pair(actor, requester)
        connection.execute(
            "INSERT OR IGNORE INTO friendships(user_low_id, user_high_id) VALUES (?, ?)",
            (low, high),
        )
        connection.execute(
            """
            UPDATE friend_requests
            SET status = 'accepted', updated_at = CURRENT_TIMESTAMP
            WHERE id = ? AND recipient_id = ? AND status = 'pending'
            """,
            (request_id, actor),
        )
        connection.execute(
            """
            UPDATE friend_requests
            SET status = 'declined', updated_at = CURRENT_TIMESTAMP
            WHERE requester_id = ? AND recipient_id = ? AND status = 'pending'
            """,
            (actor, requester),
        )
    return True


def decline_friend_request(connection, context, request_id):
    actor = _actor_id(context)
    if type(request_id) is not str or not request_id.strip():
        raise FriendStoreError("A valid request identifier is required.")
    with _write_transaction(connection):
        _require_existing_user(connection, actor)
        result = connection.execute(
            """
            UPDATE friend_requests
            SET status = 'declined', updated_at = CURRENT_TIMESTAMP
            WHERE id = ? AND recipient_id = ? AND status = 'pending'
            """,
            (request_id, actor),
        )
        if result.rowcount != 1:
            raise FriendStoreError("This incoming request is unavailable.")
    return True


def cancel_friend_request(connection, context, request_id):
    actor = _actor_id(context)
    if type(request_id) is not str or not request_id.strip():
        raise FriendStoreError("A valid request identifier is required.")
    with _write_transaction(connection):
        _require_existing_user(connection, actor)
        result = connection.execute(
            """
            UPDATE friend_requests
            SET status = 'cancelled', updated_at = CURRENT_TIMESTAMP
            WHERE id = ? AND requester_id = ? AND status = 'pending'
            """,
            (request_id, actor),
        )
        if result.rowcount != 1:
            raise FriendStoreError("This outgoing request is unavailable.")
    return True


def list_incoming_requests(connection, context):
    actor = _actor_id(context)
    _require_existing_user(connection, actor)
    return connection.execute(
        """
        SELECT r.id, r.requester_id, r.created_at FROM friend_requests AS r
        JOIN users AS requester ON requester.id = r.requester_id
        WHERE r.recipient_id = ? AND r.status = 'pending'
          AND requester.active = 1
          AND NOT EXISTS (
              SELECT 1 FROM friend_blocks AS b
              WHERE (b.blocker_id = ? AND b.blocked_id = requester.id)
                 OR (b.blocker_id = requester.id AND b.blocked_id = ?)
          )
          AND NOT EXISTS (
              SELECT 1 FROM friend_mutes AS m
              WHERE (m.muter_id = ? AND m.muted_id = requester.id)
                 OR (m.muter_id = requester.id AND m.muted_id = ?)
          )
        ORDER BY r.created_at, r.id
        """,
        (actor, actor, actor, actor, actor),
    ).fetchall()


def list_outgoing_requests(connection, context):
    actor = _actor_id(context)
    _require_existing_user(connection, actor)
    return connection.execute(
        """
        SELECT r.id, r.recipient_id, r.created_at FROM friend_requests AS r
        JOIN users AS recipient ON recipient.id = r.recipient_id
        WHERE r.requester_id = ? AND r.status = 'pending'
          AND recipient.active = 1
          AND NOT EXISTS (
              SELECT 1 FROM friend_blocks AS b
              WHERE (b.blocker_id = ? AND b.blocked_id = recipient.id)
                 OR (b.blocker_id = recipient.id AND b.blocked_id = ?)
          )
          AND NOT EXISTS (
              SELECT 1 FROM friend_mutes AS m
              WHERE (m.muter_id = ? AND m.muted_id = recipient.id)
                 OR (m.muter_id = recipient.id AND m.muted_id = ?)
          )
        ORDER BY r.created_at, r.id
        """,
        (actor, actor, actor, actor, actor),
    ).fetchall()


def list_friends(connection, context):
    actor = _actor_id(context)
    _require_existing_user(connection, actor)
    return connection.execute(
        """
        SELECT CASE WHEN f.user_low_id = ? THEN f.user_high_id ELSE f.user_low_id END AS friend_id,
               f.created_at
        FROM friendships AS f
        JOIN users AS friend
          ON friend.id = CASE
              WHEN f.user_low_id = ? THEN f.user_high_id
              ELSE f.user_low_id
          END
        WHERE (f.user_low_id = ? OR f.user_high_id = ?)
          AND friend.active = 1
          AND NOT EXISTS (
              SELECT 1 FROM friend_blocks AS b
              WHERE (b.blocker_id = ? AND b.blocked_id = friend.id)
                 OR (b.blocker_id = friend.id AND b.blocked_id = ?)
          )
        ORDER BY f.created_at, friend_id
        """,
        (actor, actor, actor, actor, actor, actor),
    ).fetchall()


def remove_friend(connection, context, friend_id):
    actor = _actor_id(context)
    if type(friend_id) is not str or not friend_id.strip() or friend_id == actor:
        raise FriendStoreError("A valid friend account is required.")
    pair = _friend_pair(actor, friend_id)
    with _write_transaction(connection):
        _require_existing_user(connection, actor)
        result = connection.execute(
            "DELETE FROM friendships WHERE user_low_id = ? AND user_high_id = ?",
            pair,
        )
        if result.rowcount != 1:
            raise FriendStoreError("This friendship is unavailable.")
    return True


def mute_user(connection, context, muted_id):
    actor = _actor_id(context)
    if type(muted_id) is not str or not muted_id.strip() or muted_id == actor:
        raise FriendStoreError("A valid account is required.")
    with _write_transaction(connection):
        _require_existing_user(connection, actor)
        _require_existing_user(connection, muted_id)
        if _blocked_either_way(connection, actor, muted_id):
            raise FriendStoreError("This account is not available to mute.")
        connection.execute(
            "INSERT OR IGNORE INTO friend_mutes(muter_id, muted_id) VALUES (?, ?)",
            (actor, muted_id),
        )
    return True


def unmute_user(connection, context, muted_id):
    actor = _actor_id(context)
    if type(muted_id) is not str or not muted_id.strip():
        raise FriendStoreError("A valid account is required.")
    with _write_transaction(connection):
        _require_existing_user(connection, actor)
        result = connection.execute(
            "DELETE FROM friend_mutes WHERE muter_id = ? AND muted_id = ?",
            (actor, muted_id),
        )
        if result.rowcount != 1:
            raise FriendStoreError("This mute is unavailable.")
    return True


def list_muted_users(connection, context):
    actor = _actor_id(context)
    _require_existing_user(connection, actor)
    return connection.execute(
        """
        SELECT muted_id, created_at FROM friend_mutes
        WHERE muter_id = ? ORDER BY created_at, muted_id
        """,
        (actor,),
    ).fetchall()


def block_user(connection, context, blocked_id):
    actor = _actor_id(context)
    if type(blocked_id) is not str or not blocked_id.strip() or blocked_id == actor:
        raise FriendStoreError("A valid account is required.")
    with _write_transaction(connection):
        _require_existing_user(connection, actor)
        _require_existing_user(connection, blocked_id)
        connection.execute(
            "INSERT OR IGNORE INTO friend_blocks(blocker_id, blocked_id) VALUES (?, ?)",
            (actor, blocked_id),
        )
        pair = _friend_pair(actor, blocked_id)
        connection.execute(
            "DELETE FROM friendships WHERE user_low_id = ? AND user_high_id = ?",
            pair,
        )
        connection.execute(
            """
            UPDATE friend_requests SET status = 'cancelled',
                updated_at = CURRENT_TIMESTAMP
            WHERE status = 'pending'
              AND ((requester_id = ? AND recipient_id = ?)
                OR (requester_id = ? AND recipient_id = ?))
            """,
            (actor, blocked_id, blocked_id, actor),
        )
    return True



def list_blocked_users(connection, context):
    actor = _actor_id(context)
    _require_existing_user(connection, actor)
    return connection.execute(
        """
        SELECT blocked_id, created_at FROM friend_blocks
        WHERE blocker_id = ? ORDER BY created_at, blocked_id
        """,
        (actor,),
    ).fetchall()


def _require_friend_moderator(connection, context):
    """Authorize from persisted active staff assignment, not session role."""
    actor = _actor_id(context)
    row = connection.execute(
        """
        SELECT u.role, s.role
        FROM users AS u
        LEFT JOIN staff_members AS s
          ON s.user_id = u.id AND s.status = 'active'
        WHERE u.id = ? AND u.active = 1
        """,
        (actor,),
    ).fetchone()
    if row is None:
        raise FriendStoreError("Moderator permission is required.")
    account_role = row[0].strip().lower() if type(row[0]) is str else ""
    staff_role = row[1].strip().lower() if type(row[1]) is str else ""
    if account_role == "owner":
        return actor, "owner"
    if staff_role not in {"admin", "moderator"}:
        raise FriendStoreError("Moderator permission is required.")
    return actor, staff_role


def list_friend_report_history(connection, context, limit=50):
    moderator_id, role = _require_friend_moderator(connection, context)
    if type(limit) is not int or limit < 1 or limit > 100:
        raise FriendStoreError("Moderation history limit is outside the allowed range.")
    _require_existing_user(connection, moderator_id)
    if role == "moderator":
        return connection.execute(
            """
            SELECT e.id, e.report_id, e.moderator_id, e.decision,
                   e.moderator_note, e.created_at,
                   r.reporter_id, r.reported_id, r.category, r.status
            FROM friend_report_moderation_events AS e
            LEFT JOIN friend_reports AS r ON r.id = e.report_id
            WHERE e.moderator_id = ?
            ORDER BY e.created_at DESC, e.id DESC
            LIMIT ?
            """,
            (moderator_id, limit),
        ).fetchall()
    return connection.execute(
        """
        SELECT e.id, e.report_id, e.moderator_id, e.decision,
               e.moderator_note, e.created_at,
               r.reporter_id, r.reported_id, r.category, r.status
        FROM friend_report_moderation_events AS e
        LEFT JOIN friend_reports AS r ON r.id = e.report_id
        ORDER BY e.created_at DESC, e.id DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()


def list_pending_friend_reports(connection, context, limit=50):
    moderator_id, _role = _require_friend_moderator(connection, context)
    if type(limit) is not int or limit < 1 or limit > 100:
        raise FriendStoreError("Moderation queue limit is outside the allowed range.")
    _require_existing_user(connection, moderator_id)
    return connection.execute(
        """
        SELECT r.id, r.reporter_id, r.reported_id, r.category, r.details, r.created_at
        FROM friend_reports AS r
        WHERE r.status = 'pending'
          AND r.reporter_id != ?
          AND r.reported_id != ?
        ORDER BY r.created_at, r.id
        LIMIT ?
        """,
        (moderator_id, moderator_id, limit),
    ).fetchall()


def review_friend_report(connection, context, report_id, decision, moderator_note=""):
    moderator_id, role = _require_friend_moderator(connection, context)
    if type(report_id) is not str or not report_id.strip() or len(report_id) > 128:
        raise FriendStoreError("A valid report identifier is required.")
    if type(decision) is not str or decision not in {"reviewed", "dismissed", "actioned"}:
        raise FriendStoreError("Choose a valid moderation decision.")
    if type(moderator_note) is not str or len(moderator_note) > 500:
        raise FriendStoreError("Moderator notes must be 500 characters or fewer.")
    with _write_transaction(connection):
        moderator_id, role = _require_friend_moderator(connection, context)
        if decision == "actioned" and role not in {"owner", "admin"}:
            raise FriendStoreError("Only an owner or admin can action a report.")
        _require_existing_user(connection, moderator_id)
        report = connection.execute(
            "SELECT status, reporter_id, reported_id FROM friend_reports WHERE id = ?",
            (report_id,),
        ).fetchone()
        if report is None or report[0] != "pending":
            raise FriendStoreError("This report is no longer pending or is unavailable.")
        if moderator_id in {report[1], report[2]}:
            raise FriendStoreError("You cannot moderate a report involving your own account.")
        result = connection.execute(
            "UPDATE friend_reports SET status = ? WHERE id = ? AND status = 'pending'",
            (decision, report_id),
        )
        if result.rowcount != 1:
            raise FriendStoreError("This report was already reviewed.")
        connection.execute(
            """
            INSERT INTO friend_report_moderation_events
                (id, report_id, moderator_id, decision, moderator_note)
            VALUES (?, ?, ?, ?, ?)
            """,
            (uuid.uuid4().hex, report_id, moderator_id, decision, moderator_note.strip()),
        )
    return True


def submit_friend_report_appeal(connection, context, report_id, appeal_details):
    actor = _actor_id(context)
    if type(report_id) is not str or not report_id.strip() or len(report_id) > 128:
        raise FriendStoreError("A valid report identifier is required.")
    if type(appeal_details) is not str or not appeal_details.strip() or len(appeal_details) > 500:
        raise FriendStoreError("Appeal details must contain 1–500 characters.")
    appeal_id = uuid.uuid4().hex
    with _write_transaction(connection):
        _require_existing_user(connection, actor)
        report = connection.execute(
            "SELECT reporter_id, reported_id, status FROM friend_reports WHERE id = ?",
            (report_id,),
        ).fetchone()
        if report is None or actor not in {report[0], report[1]}:
            raise FriendStoreError("You may appeal only a report involving your account.")
        if report[2] == "pending":
            raise FriendStoreError("A pending report cannot be appealed yet.")
        try:
            connection.execute(
                """
                INSERT INTO friend_report_appeals
                    (id, report_id, appellant_id, appeal_details)
                VALUES (?, ?, ?, ?)
                """,
                (appeal_id, report_id, actor, appeal_details.strip()),
            )
        except sqlite3.IntegrityError as exc:
            raise FriendStoreError("An appeal has already been submitted for this report.") from exc
    return appeal_id


def list_pending_friend_report_appeals(connection, context, limit=50):
    moderator_id, _role = _require_friend_moderator(connection, context)
    if type(limit) is not int or limit < 1 or limit > 100:
        raise FriendStoreError("Appeal queue limit is outside the allowed range.")
    _require_existing_user(connection, moderator_id)
    return connection.execute(
        """
        SELECT a.id, a.report_id, a.appellant_id, a.appeal_details,
               a.created_at, r.reporter_id, r.reported_id, r.category, r.status
        FROM friend_report_appeals AS a
        JOIN friend_reports AS r ON r.id = a.report_id
        WHERE a.status = 'pending'
          AND r.reporter_id != ?
          AND r.reported_id != ?
        ORDER BY a.created_at, a.id
        LIMIT ?
        """,
        (moderator_id, moderator_id, limit),
    ).fetchall()


def list_friend_report_appeal_history(connection, context, limit=50):
    reviewer_id, role = _require_friend_moderator(connection, context)
    if type(limit) is not int or limit < 1 or limit > 100:
        raise FriendStoreError("Appeal history limit is outside the allowed range.")
    _require_existing_user(connection, reviewer_id)
    if role == "moderator":
        return connection.execute(
            """
            SELECT id, appeal_id, report_id, reviewer_id, decision,
                   reviewer_note, created_at
            FROM friend_report_appeal_events
            WHERE reviewer_id = ?
            ORDER BY created_at DESC, id DESC
            LIMIT ?
            """,
            (reviewer_id, limit),
        ).fetchall()
    return connection.execute(
        """
        SELECT id, appeal_id, report_id, reviewer_id, decision,
               reviewer_note, created_at
        FROM friend_report_appeal_events
        ORDER BY created_at DESC, id DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()


def review_friend_report_appeal(connection, context, appeal_id, decision, reviewer_note=""):
    reviewer_id, _role = _require_friend_moderator(connection, context)
    if type(appeal_id) is not str or not appeal_id.strip() or len(appeal_id) > 128:
        raise FriendStoreError("A valid appeal identifier is required.")
    if type(decision) is not str or decision not in {"accepted", "rejected"}:
        raise FriendStoreError("Choose a valid appeal decision.")
    if type(reviewer_note) is not str or len(reviewer_note) > 500:
        raise FriendStoreError("Reviewer notes must be 500 characters or fewer.")
    with _write_transaction(connection):
        reviewer_id, _role = _require_friend_moderator(connection, context)
        _require_existing_user(connection, reviewer_id)
        appeal = connection.execute(
            """
            SELECT a.status, r.reporter_id, r.reported_id, a.report_id
            FROM friend_report_appeals AS a
            JOIN friend_reports AS r ON r.id = a.report_id
            WHERE a.id = ?
            """,
            (appeal_id,),
        ).fetchone()
        if appeal is None or appeal[0] != "pending":
            raise FriendStoreError("This appeal is no longer pending or is unavailable.")
        if reviewer_id in {appeal[1], appeal[2]}:
            raise FriendStoreError("You cannot review an appeal involving your own account.")
        result = connection.execute(
            """
            UPDATE friend_report_appeals
            SET status = ?, reviewer_id = ?, reviewer_note = ?,
                reviewed_at = CURRENT_TIMESTAMP
            WHERE id = ? AND status = 'pending'
            """,
            (decision, reviewer_id, reviewer_note.strip(), appeal_id),
        )
        if result.rowcount != 1:
            raise FriendStoreError("This appeal was already reviewed.")
        connection.execute(
            """
            INSERT INTO friend_report_appeal_events
                (id, appeal_id, report_id, reviewer_id, decision, reviewer_note)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                uuid.uuid4().hex, appeal_id, appeal[3], reviewer_id,
                decision, reviewer_note.strip(),
            ),
        )
    return True


def report_user(connection, context, reported_id, category, details=""):
    actor = _actor_id(context)
    allowed_categories = {
        "spam", "harassment", "impersonation",
        "inappropriate_content", "other",
    }
    if type(reported_id) is not str or not reported_id.strip() or reported_id == actor:
        raise FriendStoreError("A valid account to report is required.")
    if type(category) is not str or category not in allowed_categories:
        raise FriendStoreError("Choose an available report category.")
    if type(details) is not str or len(details) > 500:
        raise FriendStoreError("Report details must be 500 characters or fewer.")
    report_id = uuid.uuid4().hex
    with _write_transaction(connection):
        _require_existing_user(connection, actor)
        _require_existing_user(connection, reported_id)
        recent_reports = connection.execute(
            """
            SELECT COUNT(*) FROM friend_reports
            WHERE reporter_id = ?
              AND created_at >= datetime('now', '-1 day')
            """,
            (actor,),
        ).fetchone()[0]
        if recent_reports >= 5:
            raise FriendStoreError("Daily report limit reached.")
        connection.execute(
            """
            INSERT INTO friend_reports(id, reporter_id, reported_id, category, details)
            VALUES (?, ?, ?, ?, ?)
            """,
            (report_id, actor, reported_id, category, details.strip()),
        )
    return report_id


def unblock_user(connection, context, blocked_id):
    actor = _actor_id(context)
    if type(blocked_id) is not str or not blocked_id.strip():
        raise FriendStoreError("A valid account is required.")
    with _write_transaction(connection):
        _require_existing_user(connection, actor)
        result = connection.execute(
            "DELETE FROM friend_blocks WHERE blocker_id = ? AND blocked_id = ?",
            (actor, blocked_id),
        )
        if result.rowcount != 1:
            raise FriendStoreError("This block is unavailable.")
    return True
