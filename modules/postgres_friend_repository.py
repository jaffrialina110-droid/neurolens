"""PostgreSQL repository operations for the isolated NeuroSocial staging schema.

This is a separate PostgreSQL implementation, not a SQL translation layer for
the SQLite friend store. It is not wired into app.py or any public UI.
"""

import uuid

from modules.authenticated_context import is_verified_authenticated_context


class PostgresFriendRepositoryError(ValueError):
    """Raised for invalid or unauthorized staging friend operations."""


class PostgresFriendRepository:
    """Small PostgreSQL repository; caller owns the connection lifecycle."""

    def __init__(self, connection):
        if connection is None or not callable(getattr(connection, "execute", None)):
            raise PostgresFriendRepositoryError("A valid PostgreSQL connection is required.")
        self._connection = connection

    @staticmethod
    def _actor_id(context):
        if not is_verified_authenticated_context(context):
            raise PostgresFriendRepositoryError("A verified server account context is required.")
        actor = context.legacy_user_id
        if (
            context.identity_source != "legacy_app"
            or type(actor) is not str
            or not actor.strip()
            or actor != actor.strip()
        ):
            raise PostgresFriendRepositoryError("The authenticated account context is invalid.")
        return actor

    def _lock_active_accounts(self, *account_ids):
        unique_ids = sorted(set(account_ids))
        rows = self._connection.execute(
            """
            SELECT id, active FROM users
            WHERE id = ANY(%s)
            ORDER BY id
            FOR UPDATE
            """,
            (unique_ids,),
        ).fetchall()
        active = {row[0] for row in rows if row[1] is True}
        if active != set(unique_ids):
            raise PostgresFriendRepositoryError("The requested account is unavailable.")

    def send_friend_request(self, context, recipient_id):
        """Create a pending request with pair locks and an actor-scoped daily cap."""
        actor = self._actor_id(context)
        if (
            type(recipient_id) is not str
            or not recipient_id.strip()
            or recipient_id != recipient_id.strip()
            or len(recipient_id) > 128
        ):
            raise PostgresFriendRepositoryError("A valid recipient account is required.")
        if actor == recipient_id:
            raise PostgresFriendRepositoryError("You cannot send a friend request to yourself.")

        # Sorted row locks serialize both directions of a pair and concurrent
        # sends by one actor, protecting reciprocal-request and rate-limit checks.
        self._lock_active_accounts(actor, recipient_id)
        recent = self._connection.execute(
            """
            SELECT COUNT(*) FROM friend_request_events
            WHERE requester_id = %s
              AND created_at >= CURRENT_TIMESTAMP - INTERVAL '1 day'
            """,
            (actor,),
        ).fetchone()[0]
        if recent >= 20:
            raise PostgresFriendRepositoryError("Daily friend request limit reached.")

        blocked = self._connection.execute(
            """
            SELECT 1 FROM friend_blocks
            WHERE (blocker_id = %s AND blocked_id = %s)
               OR (blocker_id = %s AND blocked_id = %s)
            LIMIT 1
            """,
            (actor, recipient_id, recipient_id, actor),
        ).fetchone()
        if blocked is not None:
            raise PostgresFriendRepositoryError("This friend request is not available.")

        low, high = sorted((actor, recipient_id))
        friendship = self._connection.execute(
            "SELECT 1 FROM friendships WHERE user_low_id = %s AND user_high_id = %s",
            (low, high),
        ).fetchone()
        if friendship is not None:
            raise PostgresFriendRepositoryError("These accounts are already friends.")

        pending = self._connection.execute(
            """
            SELECT 1 FROM friend_requests
            WHERE status = 'pending'
              AND ((requester_id = %s AND recipient_id = %s)
                OR (requester_id = %s AND recipient_id = %s))
            LIMIT 1
            """,
            (actor, recipient_id, recipient_id, actor),
        ).fetchone()
        if pending is not None:
            raise PostgresFriendRepositoryError(
                "A friend request is already pending between these accounts."
            )

        preference = self._connection.execute(
            "SELECT allow_requests FROM friend_request_preferences WHERE user_id = %s",
            (recipient_id,),
        ).fetchone()
        if preference is not None and preference[0] is False:
            raise PostgresFriendRepositoryError("This account is not accepting friend requests.")

        request_id = str(uuid.uuid4())
        self._connection.execute(
            """
            INSERT INTO friend_requests(id, requester_id, recipient_id)
            VALUES (%s, %s, %s)
            """,
            (request_id, actor, recipient_id),
        )
        self._connection.execute(
            """
            INSERT INTO friend_request_events(id, requester_id, recipient_id)
            VALUES (%s, %s, %s)
            """,
            (request_id, actor, recipient_id),
        )
        return request_id

    def accept_friend_request(self, context, request_id):
        """Accept only the recipient-owned pending request; create pair once."""
        actor = self._actor_id(context)
        if type(request_id) is not str or not request_id.strip() or len(request_id) > 128:
            raise PostgresFriendRepositoryError("A valid request identifier is required.")
        request = self._connection.execute(
            """
            SELECT requester_id, recipient_id FROM friend_requests
            WHERE id = %s AND status = 'pending'
            FOR UPDATE
            """,
            (request_id,),
        ).fetchone()
        if request is None or request[1] != actor:
            raise PostgresFriendRepositoryError("This incoming request is unavailable.")
        requester = request[0]
        self._lock_active_accounts(actor, requester)
        blocked = self._connection.execute(
            """
            SELECT 1 FROM friend_blocks
            WHERE (blocker_id = %s AND blocked_id = %s)
               OR (blocker_id = %s AND blocked_id = %s)
            LIMIT 1
            """,
            (actor, requester, requester, actor),
        ).fetchone()
        if blocked is not None:
            raise PostgresFriendRepositoryError("This friend request is not available.")

        low, high = sorted((actor, requester))
        self._connection.execute(
            """
            INSERT INTO friendships(user_low_id, user_high_id)
            VALUES (%s, %s)
            ON CONFLICT (user_low_id, user_high_id) DO NOTHING
            """,
            (low, high),
        )
        updated = self._connection.execute(
            """
            UPDATE friend_requests
            SET status = 'accepted', updated_at = CURRENT_TIMESTAMP
            WHERE id = %s AND recipient_id = %s AND status = 'pending'
            RETURNING id
            """,
            (request_id, actor),
        ).fetchone()
        if updated is None:
            raise PostgresFriendRepositoryError("This incoming request is unavailable.")
        return request_id

    def decline_friend_request(self, context, request_id):
        """Decline only a pending request addressed to the authenticated actor."""
        actor = self._actor_id(context)
        if type(request_id) is not str or not request_id.strip() or len(request_id) > 128:
            raise PostgresFriendRepositoryError("A valid request identifier is required.")
        updated = self._connection.execute(
            """
            UPDATE friend_requests
            SET status = 'declined', updated_at = CURRENT_TIMESTAMP
            WHERE id = %s AND recipient_id = %s AND status = 'pending'
            RETURNING id
            """,
            (request_id, actor),
        ).fetchone()
        if updated is None:
            raise PostgresFriendRepositoryError("This incoming request is unavailable.")
        return request_id
