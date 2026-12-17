"""PostgreSQL friend mini-game repository for isolated NeuroSocial staging.

The staging application reaches this repository through the gated
PostgreSQL NeuroSocial runtime; it is separate from the SQLite service and
remains disabled unless the staging feature flag and dedicated database are
configured. Challenge payloads are participant-specific; scores are
server-computed and the games are casual play, not cognitive assessments.
"""

import json
import secrets
import uuid

from modules.authenticated_context import is_verified_postgres_context


class PostgresFriendGameError(ValueError):
    """Raised for invalid or unauthorized PostgreSQL mini-game actions."""


GAME_TYPES = ("memory_sequence", "attention_search")


def _actor_id(context):
    if not is_verified_postgres_context(context):
        raise PostgresFriendGameError("A verified linked PostgreSQL account context is required.")
    return context.postgres_user_id


def _new_challenge(game_type):
    if game_type == "memory_sequence":
        return {"sequence": "".join(secrets.choice("0123456789") for _ in range(6)), "length": 6}
    if game_type == "attention_search":
        symbols = ["●", "▲", "■", "◆"]
        secrets.SystemRandom().shuffle(symbols)
        return {"symbols": symbols, "target_symbol": "◆", "target_index": symbols.index("◆")}
    raise PostgresFriendGameError("This mini-game is not available.")


def _decode_json(value):
    if isinstance(value, str):
        return json.loads(value)
    return value


class PostgresFriendGameRepository:
    """PostgreSQL game operations; caller owns commit/rollback lifecycle."""

    def __init__(self, connection):
        if connection is None or not callable(getattr(connection, "execute", None)):
            raise PostgresFriendGameError("A valid PostgreSQL connection is required.")
        self._connection = connection

    def _ensure_active_accounts(self, *account_ids):
        ids = sorted(set(account_ids))
        rows = self._connection.execute(
            "SELECT id FROM users WHERE id = ANY(%s) AND active IS TRUE",
            (ids,),
        ).fetchall()
        if {row[0] for row in rows} != set(ids):
            raise PostgresFriendGameError("The requested account is unavailable.")

    def _lock_active_accounts(self, *account_ids):
        ids = sorted(set(account_ids))
        rows = self._connection.execute(
            """
            SELECT id, active FROM users
            WHERE id = ANY(%s)
            ORDER BY id
            FOR UPDATE
            """,
            (ids,),
        ).fetchall()
        active = {row[0] for row in rows if row[1] is True}
        if active != set(ids):
            raise PostgresFriendGameError("The requested account is unavailable.")

    def _require_friendship(self, first, second):
        low, high = sorted((first, second))
        row = self._connection.execute(
            """
            SELECT 1 FROM friendships AS f
            WHERE f.user_low_id = %s AND f.user_high_id = %s
              AND NOT EXISTS (
                  SELECT 1 FROM friend_blocks AS b
                  WHERE (b.blocker_id = %s AND b.blocked_id = %s)
                     OR (b.blocker_id = %s AND b.blocked_id = %s)
              )
            """,
            (low, high, first, second, second, first),
        ).fetchone()
        if row is None:
            raise PostgresFriendGameError("A confirmed, unblocked friendship is required to play.")

    def _locked_participant_session(self, actor, game_id):
        """Lock accounts before the game row, matching friend-graph lock order."""
        initial = self._participant_session(actor, game_id)
        other = initial[2] if actor == initial[1] else initial[1]
        self._lock_active_accounts(actor, other)

        row = self._participant_session(actor, game_id, lock=True)
        if row[1:3] != initial[1:3]:
            raise PostgresFriendGameError("This game session is unavailable.")
        other = row[2] if actor == row[1] else row[1]
        self._require_friendship(actor, other)
        return row, other

    def create_challenge(self, context, friend_id, game_type):
        actor = _actor_id(context)
        if type(friend_id) is not str or not friend_id.strip() or friend_id == actor:
            raise PostgresFriendGameError("A valid friend account is required.")
        if type(game_type) is not str or game_type not in GAME_TYPES:
            raise PostgresFriendGameError("This mini-game is not available.")
        self._lock_active_accounts(actor, friend_id)
        self._require_friendship(actor, friend_id)
        game_id = uuid.uuid4().hex
        challenger_challenge = _new_challenge(game_type)
        opponent_challenge = _new_challenge(game_type)
        if (
            game_type == "attention_search"
            and opponent_challenge["target_index"] == challenger_challenge["target_index"]
        ):
            # Keep each friend's private target distinct without exposing either payload.
            opponent_challenge["symbols"] = (
                opponent_challenge["symbols"][1:] + opponent_challenge["symbols"][:1]
            )
            opponent_challenge["target_index"] = opponent_challenge["symbols"].index(
                opponent_challenge["target_symbol"]
            )
        challenger_data = json.dumps(challenger_challenge, separators=(",", ":"))
        opponent_data = json.dumps(opponent_challenge, separators=(",", ":"))
        self._connection.execute(
            """
            INSERT INTO friend_game_sessions
                (id, challenger_id, opponent_id, game_type, status,
                 challenge_data, opponent_challenge_data)
            VALUES (%s, %s, %s, %s, 'pending', %s::jsonb, %s::jsonb)
            """,
            (game_id, actor, friend_id, game_type, challenger_data, opponent_data),
        )
        return game_id

    def _participant_session(self, actor, game_id, lock=False):
        if type(game_id) is not str or not game_id.strip() or len(game_id) > 128:
            raise PostgresFriendGameError("A valid game session is required.")
        suffix = " FOR UPDATE" if lock else ""
        row = self._connection.execute(
            """
            SELECT id, challenger_id, opponent_id, game_type, status,
                   challenge_data, opponent_challenge_data,
                   challenger_score, opponent_score, created_at
            FROM friend_game_sessions
            WHERE id = %s AND (challenger_id = %s OR opponent_id = %s)
            """ + suffix,
            (game_id, actor, actor),
        ).fetchone()
        if row is None:
            raise PostgresFriendGameError("This game session is unavailable.")
        return row

    @staticmethod
    def _my_challenge(row, actor):
        if actor == row[1]:
            value = row[5]
        elif actor == row[2]:
            value = row[6]
        else:
            raise PostgresFriendGameError("This game session is unavailable.")
        if not value:
            raise PostgresFriendGameError("This older game challenge must be restarted.")
        return _decode_json(value)

    @staticmethod
    def _session_view(row, actor, include_challenge=False):
        if actor not in (row[1], row[2]):
            raise PostgresFriendGameError("This game session is unavailable.")
        is_challenger = actor == row[1]
        result = {
            "id": row[0],
            "challenger_id": row[1],
            "opponent_id": row[2],
            "game_type": row[3],
            "status": row[4],
            "my_score": row[7] if is_challenger else row[8],
            "friend_score": row[8] if is_challenger else row[7],
            "created_at": row[9],
        }
        if include_challenge:
            result["challenge"] = (
                None if actor == row[2] and row[4] in ("pending", "declined")
                else PostgresFriendGameRepository._my_challenge(row, actor)
            )
        return result

    def get_session(self, context, game_id):
        actor = _actor_id(context)
        row, _other = self._locked_participant_session(actor, game_id)
        return self._session_view(row, actor, include_challenge=True)

    def list_sessions(self, context, status=None):
        actor = _actor_id(context)
        allowed = (None, "pending", "active", "completed", "declined", "cancelled")
        if status not in allowed:
            raise PostgresFriendGameError("This game status filter is not available.")
        self._ensure_active_accounts(actor)
        query = """
            SELECT id, challenger_id, opponent_id, game_type, status,
                   challenge_data, opponent_challenge_data,
                   challenger_score, opponent_score, created_at
            FROM friend_game_sessions
            WHERE (challenger_id = %s OR opponent_id = %s)
        """
        parameters = [actor, actor]
        if status is not None:
            query += " AND status = %s"
            parameters.append(status)
        query += " ORDER BY created_at DESC, id"
        rows = self._connection.execute(query, tuple(parameters)).fetchall()
        result = []
        for row in rows:
            other = row[2] if actor == row[1] else row[1]
            try:
                self._ensure_active_accounts(actor, other)
                self._require_friendship(actor, other)
            except PostgresFriendGameError:
                continue
            result.append(self._session_view(row, actor))
        return result

    def accept_challenge(self, context, game_id):
        actor = _actor_id(context)
        row, _other = self._locked_participant_session(actor, game_id)
        if row[2] != actor or row[4] != "pending":
            raise PostgresFriendGameError("This incoming game challenge is unavailable.")
        self._my_challenge(row, actor)
        updated = self._connection.execute(
            """
            UPDATE friend_game_sessions
            SET status = 'active', updated_at = CURRENT_TIMESTAMP
            WHERE id = %s AND opponent_id = %s AND status = 'pending'
            RETURNING id
            """,
            (game_id, actor),
        ).fetchone()
        if updated is None:
            raise PostgresFriendGameError("This incoming game challenge is unavailable.")
        return True

    def decline_challenge(self, context, game_id):
        actor = _actor_id(context)
        row, _other = self._locked_participant_session(actor, game_id)
        if row[2] != actor or row[4] != "pending":
            raise PostgresFriendGameError("This incoming game challenge is unavailable.")
        updated = self._connection.execute(
            """
            UPDATE friend_game_sessions
            SET status = 'declined', updated_at = CURRENT_TIMESTAMP
            WHERE id = %s AND opponent_id = %s AND status = 'pending'
            RETURNING id
            """,
            (game_id, actor),
        ).fetchone()
        if updated is None:
            raise PostgresFriendGameError("This incoming game challenge is unavailable.")
        return True

    def submit_answer(self, context, game_id, answer):
        actor = _actor_id(context)
        row, _other = self._locked_participant_session(actor, game_id)
        if row[4] != "active":
            raise PostgresFriendGameError("This game is not accepting answers.")
        if actor == row[1]:
            score_column, existing_score = "challenger_score", row[7]
            other_score_column = "opponent_score"
        else:
            score_column, existing_score = "opponent_score", row[8]
            other_score_column = "challenger_score"
        if existing_score is not None:
            raise PostgresFriendGameError("Your answer has already been submitted.")
        challenge = self._my_challenge(row, actor)
        if row[3] == "memory_sequence":
            if type(answer) is not str or len(answer) != 6 or not answer.isascii() or not answer.isdigit():
                raise PostgresFriendGameError("Enter a six-digit sequence.")
            target = challenge["sequence"]
            score = sum(expected == actual for expected, actual in zip(target, answer))
        elif row[3] == "attention_search":
            if type(answer) is not int or not 0 <= answer <= 3:
                raise PostgresFriendGameError("Choose one of the four available positions.")
            score = int(answer == challenge["target_index"])
        else:
            raise PostgresFriendGameError("This mini-game is not available.")

        updated = self._connection.execute(
            f"""
            UPDATE friend_game_sessions
            SET {score_column} = %s,
                status = CASE
                    WHEN {other_score_column} IS NOT NULL THEN 'completed'
                    ELSE status
                END,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = %s AND status = 'active' AND {score_column} IS NULL
            RETURNING challenger_score, opponent_score
            """,
            (score, game_id),
        ).fetchone()
        if updated is None:
            raise PostgresFriendGameError("Your answer has already been submitted.")
        return score
