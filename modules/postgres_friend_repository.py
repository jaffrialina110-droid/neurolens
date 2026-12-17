"""PostgreSQL friend operations for the gated NeuroSocial staging runtime.

This is a separate PostgreSQL implementation, not a SQL translation layer for
the SQLite friend store. The staging runtime uses it only when the explicit
feature flag and dedicated PostgreSQL connection are configured.
"""

import uuid

from modules.authenticated_context import is_verified_postgres_context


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
        if not is_verified_postgres_context(context):
            raise PostgresFriendRepositoryError("A verified linked PostgreSQL account context is required.")
        return context.postgres_user_id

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

        muted = self._connection.execute(
            """
            SELECT 1 FROM friend_mutes
            WHERE (muter_id = %s AND muted_id = %s)
               OR (muter_id = %s AND muted_id = %s)
            LIMIT 1
            """,
            (actor, recipient_id, recipient_id, actor),
        ).fetchone()
        if muted is not None:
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
        """Accept a recipient-owned request using the shared account-first lock order."""
        actor = self._actor_id(context)
        if type(request_id) is not str or not request_id.strip() or len(request_id) > 128:
            raise PostgresFriendRepositoryError("A valid request identifier is required.")

        # Read the pair without locking the request row. All pair-changing
        # operations lock account rows in sorted order before touching requests.
        request = self._connection.execute(
            """
            SELECT requester_id, recipient_id FROM friend_requests
            WHERE id = %s AND status = 'pending'
            """,
            (request_id,),
        ).fetchone()
        if request is None or request[1] != actor:
            raise PostgresFriendRepositoryError("This incoming request is unavailable.")
        requester = request[0]
        self._lock_active_accounts(actor, requester)

        # Re-read and lock after acquiring both account locks. A concurrent
        # block may have cancelled the request while this transaction waited.
        request = self._connection.execute(
            """
            SELECT requester_id, recipient_id FROM friend_requests
            WHERE id = %s AND status = 'pending'
            FOR UPDATE
            """,
            (request_id,),
        ).fetchone()
        if request is None or request[0] != requester or request[1] != actor:
            raise PostgresFriendRepositoryError("This incoming request is unavailable.")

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
        self._connection.execute(
            """
            UPDATE friend_requests
            SET status = 'declined', updated_at = CURRENT_TIMESTAMP
            WHERE requester_id = %s AND recipient_id = %s AND status = 'pending'
            """,
            (actor, requester),
        )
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


    def cancel_friend_request(self, context, request_id):
        """Cancel only an outgoing pending request owned by the actor."""
        actor = self._actor_id(context)
        if type(request_id) is not str or not request_id.strip() or len(request_id) > 128:
            raise PostgresFriendRepositoryError("A valid request identifier is required.")
        updated = self._connection.execute(
            """
            UPDATE friend_requests
            SET status = 'cancelled', updated_at = CURRENT_TIMESTAMP
            WHERE id = %s AND requester_id = %s AND status = 'pending'
            RETURNING id
            """,
            (request_id, actor),
        ).fetchone()
        if updated is None:
            raise PostgresFriendRepositoryError("This outgoing request is unavailable.")
        return request_id

    def list_incoming_requests(self, context):
        actor = self._actor_id(context)
        self._lock_active_accounts(actor)
        return self._connection.execute(
            """
            SELECT r.id, r.requester_id, r.created_at
            FROM friend_requests AS r
            JOIN users AS requester ON requester.id = r.requester_id
            WHERE r.recipient_id = %s AND r.status = 'pending'
              AND requester.active IS TRUE
              AND NOT EXISTS (
                  SELECT 1 FROM friend_blocks AS b
                  WHERE (b.blocker_id = %s AND b.blocked_id = requester.id)
                     OR (b.blocker_id = requester.id AND b.blocked_id = %s)
              )
              AND NOT EXISTS (
                  SELECT 1 FROM friend_mutes AS m
                  WHERE (m.muter_id = %s AND m.muted_id = requester.id)
                     OR (m.muter_id = requester.id AND m.muted_id = %s)
              )
            ORDER BY r.created_at, r.id
            """,
            (actor, actor, actor, actor, actor),
        ).fetchall()

    def list_outgoing_requests(self, context):
        actor = self._actor_id(context)
        self._lock_active_accounts(actor)
        return self._connection.execute(
            """
            SELECT r.id, r.recipient_id, r.created_at
            FROM friend_requests AS r
            JOIN users AS recipient ON recipient.id = r.recipient_id
            WHERE r.requester_id = %s AND r.status = 'pending'
              AND recipient.active IS TRUE
              AND NOT EXISTS (
                  SELECT 1 FROM friend_blocks AS b
                  WHERE (b.blocker_id = %s AND b.blocked_id = recipient.id)
                     OR (b.blocker_id = recipient.id AND b.blocked_id = %s)
              )
              AND NOT EXISTS (
                  SELECT 1 FROM friend_mutes AS m
                  WHERE (m.muter_id = %s AND m.muted_id = recipient.id)
                     OR (m.muter_id = recipient.id AND m.muted_id = %s)
              )
            ORDER BY r.created_at, r.id
            """,
            (actor, actor, actor, actor, actor),
        ).fetchall()

    def list_friends(self, context):
        actor = self._actor_id(context)
        self._lock_active_accounts(actor)
        return self._connection.execute(
            """
            SELECT friend.id, friend.username, friend.display_name, f.created_at
            FROM friendships AS f
            JOIN users AS friend
              ON friend.id = CASE
                  WHEN f.user_low_id = %s THEN f.user_high_id
                  ELSE f.user_low_id
              END
            WHERE (f.user_low_id = %s OR f.user_high_id = %s)
              AND friend.active IS TRUE
              AND NOT EXISTS (
                  SELECT 1 FROM friend_blocks AS b
                  WHERE (b.blocker_id = %s AND b.blocked_id = friend.id)
                     OR (b.blocker_id = friend.id AND b.blocked_id = %s)
              )
            ORDER BY friend.display_name, friend.id
            """,
            (actor, actor, actor, actor, actor),
        ).fetchall()

    def remove_friend(self, context, friend_id):
        actor = self._actor_id(context)
        if type(friend_id) is not str or not friend_id.strip() or friend_id == actor:
            raise PostgresFriendRepositoryError("A valid friend account is required.")
        # Serialize friend removal with challenge creation/submission and
        # blocking. The shared account-first lock order prevents a game action
        # from passing its friendship check while this removal is in flight.
        self._lock_active_accounts(actor, friend_id)
        low, high = sorted((actor, friend_id))
        deleted = self._connection.execute(
            """
            DELETE FROM friendships
            WHERE user_low_id = %s AND user_high_id = %s
            RETURNING user_low_id
            """,
            (low, high),
        ).fetchone()
        if deleted is None:
            raise PostgresFriendRepositoryError("This friendship is unavailable.")
        self._connection.execute(
            """
            UPDATE friend_game_sessions
            SET status = 'cancelled', updated_at = CURRENT_TIMESTAMP
            WHERE status IN ('pending', 'active')
              AND ((challenger_id = %s AND opponent_id = %s)
                OR (challenger_id = %s AND opponent_id = %s))
            """,
            (actor, friend_id, friend_id, actor),
        )
        return True

    def block_user(self, context, blocked_id):
        actor = self._actor_id(context)
        if type(blocked_id) is not str or not blocked_id.strip() or blocked_id == actor:
            raise PostgresFriendRepositoryError("A valid account is required.")
        self._lock_active_accounts(actor, blocked_id)
        self._connection.execute(
            """
            INSERT INTO friend_blocks(blocker_id, blocked_id)
            VALUES (%s, %s)
            ON CONFLICT (blocker_id, blocked_id) DO NOTHING
            """,
            (actor, blocked_id),
        )
        low, high = sorted((actor, blocked_id))
        self._connection.execute(
            "DELETE FROM friendships WHERE user_low_id = %s AND user_high_id = %s",
            (low, high),
        )
        self._connection.execute(
            """
            UPDATE friend_requests
            SET status = 'cancelled', updated_at = CURRENT_TIMESTAMP
            WHERE status = 'pending'
              AND ((requester_id = %s AND recipient_id = %s)
                OR (requester_id = %s AND recipient_id = %s))
            """,
            (actor, blocked_id, blocked_id, actor),
        )
        # Account rows are locked before game-session rows, matching the
        # repository's account-first lock order and preventing stale challenges.
        self._connection.execute(
            """
            UPDATE friend_game_sessions
            SET status = 'cancelled', updated_at = CURRENT_TIMESTAMP
            WHERE status IN ('pending', 'active')
              AND ((challenger_id = %s AND opponent_id = %s)
                OR (challenger_id = %s AND opponent_id = %s))
            """,
            (actor, blocked_id, blocked_id, actor),
        )
        return True

    def unblock_user(self, context, blocked_id):
        actor = self._actor_id(context)
        if type(blocked_id) is not str or not blocked_id.strip() or blocked_id == actor:
            raise PostgresFriendRepositoryError("A valid account is required.")
        deleted = self._connection.execute(
            """
            DELETE FROM friend_blocks
            WHERE blocker_id = %s AND blocked_id = %s
            RETURNING blocked_id
            """,
            (actor, blocked_id),
        ).fetchone()
        return deleted is not None

    def list_blocked_users(self, context):
        actor = self._actor_id(context)
        self._lock_active_accounts(actor)
        return self._connection.execute(
            """
            SELECT b.blocked_id, u.username, u.display_name, b.created_at
            FROM friend_blocks AS b
            JOIN users AS u ON u.id = b.blocked_id
            WHERE b.blocker_id = %s
            ORDER BY b.created_at, b.blocked_id
            """,
            (actor,),
        ).fetchall()

    def mute_user(self, context, muted_id):
        """Hide a member from discovery and requests without removing friendship."""
        actor = self._actor_id(context)
        if type(muted_id) is not str or not muted_id.strip() or muted_id != muted_id.strip() or muted_id == actor:
            raise PostgresFriendRepositoryError("A valid account is required.")
        self._lock_active_accounts(actor, muted_id)
        blocked = self._connection.execute(
            """
            SELECT 1 FROM friend_blocks
            WHERE (blocker_id = %s AND blocked_id = %s)
               OR (blocker_id = %s AND blocked_id = %s)
            LIMIT 1
            """,
            (actor, muted_id, muted_id, actor),
        ).fetchone()
        if blocked is not None:
            raise PostgresFriendRepositoryError("This account is not available to mute.")
        self._connection.execute(
            """
            INSERT INTO friend_mutes(muter_id, muted_id)
            VALUES (%s, %s)
            ON CONFLICT (muter_id, muted_id) DO NOTHING
            """,
            (actor, muted_id),
        )
        return True

    def unmute_user(self, context, muted_id):
        """Remove only the actor's mute; existing friendship is unchanged."""
        actor = self._actor_id(context)
        if (
            type(muted_id) is not str
            or not muted_id.strip()
            or muted_id != muted_id.strip()
            or len(muted_id) > 128
        ):
            raise PostgresFriendRepositoryError("A valid account is required.")
        self._lock_active_accounts(actor)
        deleted = self._connection.execute(
            """
            DELETE FROM friend_mutes
            WHERE muter_id = %s AND muted_id = %s
            RETURNING muted_id
            """,
            (actor, muted_id),
        ).fetchone()
        if deleted is None:
            raise PostgresFriendRepositoryError("This mute is unavailable.")
        return True

    def list_muted_users(self, context):
        """Return only the current actor's muted accounts."""
        actor = self._actor_id(context)
        self._lock_active_accounts(actor)
        return self._connection.execute(
            """
            SELECT m.muted_id, u.username, u.display_name, m.created_at
            FROM friend_mutes AS m
            JOIN users AS u ON u.id = m.muted_id
            WHERE m.muter_id = %s
            ORDER BY m.created_at, m.muted_id
            """,
            (actor,),
        ).fetchall()

    def set_request_preference(self, context, allow_requests):
        actor = self._actor_id(context)
        if type(allow_requests) is not bool:
            raise PostgresFriendRepositoryError("Request preference must be a boolean.")
        self._lock_active_accounts(actor)
        self._connection.execute(
            """
            INSERT INTO friend_request_preferences(user_id, allow_requests)
            VALUES (%s, %s)
            ON CONFLICT (user_id) DO UPDATE SET
                allow_requests = EXCLUDED.allow_requests,
                updated_at = CURRENT_TIMESTAMP
            """,
            (actor, allow_requests),
        )
        return allow_requests

    def set_discovery_preference(self, context, discoverable):
        actor = self._actor_id(context)
        if type(discoverable) is not bool:
            raise PostgresFriendRepositoryError("Discovery preference must be a boolean.")
        self._lock_active_accounts(actor)
        self._connection.execute(
            """
            INSERT INTO friend_request_preferences(user_id, discoverable)
            VALUES (%s, %s)
            ON CONFLICT (user_id) DO UPDATE SET
                discoverable = EXCLUDED.discoverable,
                updated_at = CURRENT_TIMESTAMP
            """,
            (actor, discoverable),
        )
        return discoverable

    def get_discovery_preference(self, context):
        actor = self._actor_id(context)
        self._lock_active_accounts(actor)
        row = self._connection.execute(
            "SELECT discoverable FROM friend_request_preferences WHERE user_id = %s",
            (actor,),
        ).fetchone()
        return False if row is None else bool(row[0])

    def get_request_preference(self, context):
        actor = self._actor_id(context)
        self._lock_active_accounts(actor)
        row = self._connection.execute(
            "SELECT allow_requests FROM friend_request_preferences WHERE user_id = %s",
            (actor,),
        ).fetchone()
        return True if row is None else bool(row[0])

    def search_friend_candidates(self, context, query, limit=10):
        actor = self._actor_id(context)
        if type(query) is not str or not 2 <= len(query.strip()) <= 64:
            raise PostgresFriendRepositoryError(
                "Enter at least two and no more than 64 search characters."
            )
        if type(limit) is not int or not 1 <= limit <= 20:
            raise PostgresFriendRepositoryError("Search limit is outside the allowed range.")
        self._lock_active_accounts(actor)
        escaped = query.strip().replace("!", "!!").replace("%", "!%").replace("_", "!_")
        pattern = "%" + escaped + "%"
        return self._connection.execute(
            """
            SELECT u.id, u.username, u.display_name
            FROM users AS u
            JOIN friend_request_preferences AS p ON p.user_id = u.id
            WHERE u.active IS TRUE AND u.id <> %s
              AND p.discoverable IS TRUE AND p.allow_requests IS TRUE
              AND (u.username ILIKE %s ESCAPE '!'
                   OR u.display_name ILIKE %s ESCAPE '!')
              AND NOT EXISTS (
                  SELECT 1 FROM friend_blocks AS b
                  WHERE (b.blocker_id = %s AND b.blocked_id = u.id)
                     OR (b.blocker_id = u.id AND b.blocked_id = %s)
              )
              AND NOT EXISTS (
                  SELECT 1 FROM friend_mutes AS m
                  WHERE (m.muter_id = %s AND m.muted_id = u.id)
                     OR (m.muter_id = u.id AND m.muted_id = %s)
              )
              AND NOT EXISTS (
                  SELECT 1 FROM friendships AS f
                  WHERE (f.user_low_id = %s AND f.user_high_id = u.id)
                     OR (f.user_high_id = %s AND f.user_low_id = u.id)
              )
              AND NOT EXISTS (
                  SELECT 1 FROM friend_requests AS r
                  WHERE r.status = 'pending'
                    AND ((r.requester_id = %s AND r.recipient_id = u.id)
                      OR (r.requester_id = u.id AND r.recipient_id = %s))
              )
            ORDER BY u.display_name, u.id
            LIMIT %s
            """,
            (actor, pattern, pattern, actor, actor, actor, actor, actor, actor, actor, actor, limit),
        ).fetchall()

    def report_user(self, context, reported_id, category, details=""):
        actor = self._actor_id(context)
        categories = {
            "spam", "harassment", "impersonation",
            "inappropriate_content", "other",
        }
        if type(reported_id) is not str or not reported_id.strip() or reported_id == actor:
            raise PostgresFriendRepositoryError("A valid account to report is required.")
        if type(category) is not str or category not in categories:
            raise PostgresFriendRepositoryError("Choose an available report category.")
        if type(details) is not str or len(details) > 500:
            raise PostgresFriendRepositoryError("Report details must be 500 characters or fewer.")
        self._lock_active_accounts(actor, reported_id)
        count = self._connection.execute(
            """
            SELECT COUNT(*) FROM friend_reports
            WHERE reporter_id = %s
              AND created_at >= CURRENT_TIMESTAMP - INTERVAL '1 day'
            """,
            (actor,),
        ).fetchone()[0]
        if count >= 5:
            raise PostgresFriendRepositoryError("Daily report limit reached.")
        report_id = str(uuid.uuid4())
        self._connection.execute(
            """
            INSERT INTO friend_reports(id, reporter_id, reported_id, category, details)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (report_id, actor, reported_id, category, details.strip()),
        )
        return report_id
