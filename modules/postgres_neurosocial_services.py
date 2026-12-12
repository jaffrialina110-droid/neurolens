"""Backend-neutral service seam for a future NeuroSocial PostgreSQL UI.

This adapter is deliberately not imported by app.py and does not open or own
connections. The caller supplies a connection created by an approved staging
runtime, and owns commit/rollback/close. It never authenticates a user: every
operation receives the immutable context issued by the trusted app session
accessor, and the PostgreSQL repositories re-check that context.
"""

from modules.authenticated_context import is_verified_authenticated_context
from modules.postgres_friend_repository import PostgresFriendRepository
from modules.postgres_friend_game_repository import PostgresFriendGameRepository
from modules.postgres_neurosocial_identity import (
    resolve_neurosocial_account_id,
    resolve_neurosocial_context,
)


class PostgresNeuroSocialServices:
    """Expose the NeuroSocial UI's service operations over PostgreSQL."""

    def __init__(self, connection):
        if connection is None or not callable(getattr(connection, "execute", None)):
            raise ValueError("A valid staging PostgreSQL connection is required.")
        self._connection = connection
        self._friends = PostgresFriendRepository(connection)
        self._games = PostgresFriendGameRepository(connection)

    def is_bound_to(self, connection):
        """Confirm the UI transaction connection is this service's connection."""
        return connection is self._connection

    def resolve_account_id(self, context):
        """Resolve this verified legacy session through an explicit active link."""
        return resolve_neurosocial_account_id(self._connection, context)

    def _mapped_context(self, context):
        """Resolve a fresh active link before every repository operation."""
        return resolve_neurosocial_context(self._connection, context)

    def account_label(self, context, user_id):
        """Return a safe public label for an active account in this database."""
        if not is_verified_authenticated_context(context):
            raise ValueError("A verified NeuroLens account is required.")
        if type(user_id) is not str or not user_id.strip() or user_id != user_id.strip():
            raise ValueError("A valid account is required.")
        mapped = self._mapped_context(context)
        actor_id = mapped.postgres_user_id
        row = self._connection.execute(
            """
            SELECT account.username, account.display_name
            FROM users AS account
            WHERE account.id = %s
              AND account.active IS TRUE
              AND (
                  account.id = %s
                  OR EXISTS (
                      SELECT 1 FROM friendships AS friendship
                      WHERE (friendship.user_low_id = %s AND friendship.user_high_id = account.id)
                         OR (friendship.user_low_id = account.id AND friendship.user_high_id = %s)
                  )
                  OR EXISTS (
                      SELECT 1 FROM friend_requests AS request
                      WHERE request.status = 'pending'
                        AND ((request.requester_id = %s AND request.recipient_id = account.id)
                          OR (request.requester_id = account.id AND request.recipient_id = %s))
                  )
              )
              AND NOT EXISTS (
                  SELECT 1 FROM friend_blocks AS block
                  WHERE (block.blocker_id = %s AND block.blocked_id = account.id)
                     OR (block.blocker_id = account.id AND block.blocked_id = %s)
              )
            """,
            (
                user_id, actor_id,
                actor_id, actor_id,
                actor_id, actor_id,
                actor_id, actor_id,
            ),
        ).fetchone()
        if row is None:
            return "Unavailable account"
        return row[1] or row[0] or "NeuroLens member"

    # Friend graph and privacy preferences.
    def get_request_preference(self, context):
        return self._friends.get_request_preference(self._mapped_context(context))

    def set_request_preference(self, context, allow_requests):
        return self._friends.set_request_preference(self._mapped_context(context), allow_requests)

    def get_discovery_preference(self, context):
        return self._friends.get_discovery_preference(self._mapped_context(context))

    def set_discovery_preference(self, context, discoverable):
        return self._friends.set_discovery_preference(self._mapped_context(context), discoverable)

    def search_friend_candidates(self, context, query, limit=10):
        return self._friends.search_friend_candidates(self._mapped_context(context), query, limit)

    def send_friend_request(self, context, recipient_id):
        return self._friends.send_friend_request(self._mapped_context(context), recipient_id)

    def list_incoming_requests(self, context):
        return self._friends.list_incoming_requests(self._mapped_context(context))

    def list_outgoing_requests(self, context):
        return self._friends.list_outgoing_requests(self._mapped_context(context))

    def accept_friend_request(self, context, request_id):
        return self._friends.accept_friend_request(self._mapped_context(context), request_id)

    def decline_friend_request(self, context, request_id):
        return self._friends.decline_friend_request(self._mapped_context(context), request_id)

    def cancel_friend_request(self, context, request_id):
        return self._friends.cancel_friend_request(self._mapped_context(context), request_id)

    def list_friends(self, context):
        return self._friends.list_friends(self._mapped_context(context))

    def remove_friend(self, context, friend_id):
        return self._friends.remove_friend(self._mapped_context(context), friend_id)

    def block_user(self, context, blocked_id):
        return self._friends.block_user(self._mapped_context(context), blocked_id)

    def list_blocked_users(self, context):
        return self._friends.list_blocked_users(self._mapped_context(context))

    def unblock_user(self, context, blocked_id):
        return self._friends.unblock_user(self._mapped_context(context), blocked_id)

    def mute_user(self, context, muted_id):
        return self._friends.mute_user(self._mapped_context(context), muted_id)

    def unmute_user(self, context, muted_id):
        return self._friends.unmute_user(self._mapped_context(context), muted_id)

    def list_muted_users(self, context):
        return self._friends.list_muted_users(self._mapped_context(context))

    def report_user(self, context, reported_id, category, details=""):
        return self._friends.report_user(self._mapped_context(context), reported_id, category, details)

    # Friend mini-games. The UI-facing names intentionally match its service API.
    def create_game_challenge(self, context, friend_id, game_type):
        return self._games.create_challenge(self._mapped_context(context), friend_id, game_type)

    def list_game_sessions(self, context):
        return self._games.list_sessions(self._mapped_context(context))

    def get_game_session(self, context, game_id):
        return self._games.get_session(self._mapped_context(context), game_id)

    def accept_game_challenge(self, context, game_id):
        return self._games.accept_challenge(self._mapped_context(context), game_id)

    def decline_game_challenge(self, context, game_id):
        return self._games.decline_challenge(self._mapped_context(context), game_id)

    def submit_game_answer(self, context, game_id, answer):
        return self._games.submit_answer(self._mapped_context(context), game_id, answer)
