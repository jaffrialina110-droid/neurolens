"""Small, non-clinical friend mini-games (isolated staging service).

Game scores are for casual play only. They are not cognitive assessments,
diagnostic measures, or validated reaction-time/attention measurements.
"""

import json
import secrets
import sqlite3
import uuid
from contextlib import contextmanager

from modules.authenticated_context import is_verified_authenticated_context


class FriendGameError(ValueError):
    """Raised when a friend mini-game action is invalid or unauthorized."""


GAME_TYPES = ("memory_sequence", "attention_search")


def _actor_id(context):
    if not is_verified_authenticated_context(context):
        raise FriendGameError("A verified legacy account context is required.")
    if (
        context.identity_source != "legacy_app"
        or type(context.legacy_user_id) is not str
        or not context.legacy_user_id.strip()
        or context.legacy_user_id != context.legacy_user_id.strip()
    ):
        raise FriendGameError("The authenticated account context is invalid.")
    return context.legacy_user_id


@contextmanager
def _write_transaction(connection):
    if connection.in_transaction:
        raise FriendGameError("Game operations require a clean transaction.")
    connection.execute("BEGIN IMMEDIATE")
    try:
        yield
        connection.commit()
    except Exception:
        connection.rollback()
        raise


def init_friend_game_schema(connection):
    """Create the mini-game session table against legacy text account IDs."""
    connection.execute("PRAGMA foreign_keys = ON")
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS friend_game_sessions (
            id TEXT PRIMARY KEY,
            challenger_id TEXT NOT NULL,
            opponent_id TEXT NOT NULL,
            game_type TEXT NOT NULL
                CHECK (game_type IN ('memory_sequence', 'attention_search')),
            status TEXT NOT NULL DEFAULT 'pending'
                CHECK (status IN ('pending', 'active', 'completed', 'declined')),
            challenge_data TEXT NOT NULL,
            opponent_challenge_data TEXT,
            challenger_score INTEGER,
            opponent_score INTEGER,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            CHECK (challenger_id <> opponent_id),
            FOREIGN KEY(challenger_id) REFERENCES users(id) ON DELETE CASCADE,
            FOREIGN KEY(opponent_id) REFERENCES users(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS ix_friend_game_participants
            ON friend_game_sessions(challenger_id, opponent_id, created_at);
        """
    )

    columns = {
        row[1] for row in connection.execute(
            "PRAGMA table_info(friend_game_sessions)"
        ).fetchall()
    }
    if "opponent_challenge_data" not in columns:
        connection.execute(
            "ALTER TABLE friend_game_sessions ADD COLUMN opponent_challenge_data TEXT"
        )


def _require_active_user(connection, user_id):
    row = connection.execute(
        "SELECT id FROM users WHERE id = ? AND active = 1",
        (user_id,),
    ).fetchone()
    if row is None:
        raise FriendGameError("The requested account is unavailable.")


def _require_friendship(connection, first, second):
    low, high = (first, second) if first < second else (second, first)
    row = connection.execute(
        """
        SELECT 1 FROM friendships AS f
        WHERE f.user_low_id = ? AND f.user_high_id = ?
          AND NOT EXISTS (
              SELECT 1 FROM friend_blocks AS b
              WHERE (b.blocker_id = ? AND b.blocked_id = ?)
                 OR (b.blocker_id = ? AND b.blocked_id = ?)
          )
        """,
        (low, high, first, second, second, first),
    ).fetchone()
    if row is None:
        raise FriendGameError("A confirmed friendship is required to play.")


def _new_challenge(game_type):
    if game_type == "memory_sequence":
        sequence = "".join(secrets.choice("0123456789") for _ in range(6))
        return {"sequence": sequence, "length": 6}
    if game_type == "attention_search":
        target_symbol = "◆"
        symbols = ["●", "▲", "■", target_symbol]
        secrets.SystemRandom().shuffle(symbols)
        target_index = symbols.index(target_symbol)
        return {
            "symbols": symbols,
            "target_symbol": target_symbol,
            "target_index": target_index,
        }
    raise FriendGameError("This mini-game is not available.")


def create_game_challenge(connection, context, friend_id, game_type):
    actor = _actor_id(context)
    if type(friend_id) is not str or not friend_id.strip() or friend_id == actor:
        raise FriendGameError("A valid friend account is required.")
    if type(game_type) is not str or game_type not in GAME_TYPES:
        raise FriendGameError("This mini-game is not available.")
    game_id = uuid.uuid4().hex
    challenge = _new_challenge(game_type)
    opponent_challenge = _new_challenge(game_type)
    with _write_transaction(connection):
        _require_active_user(connection, actor)
        _require_active_user(connection, friend_id)
        _require_friendship(connection, actor, friend_id)
        connection.execute(
            """
            INSERT INTO friend_game_sessions
                (id, challenger_id, opponent_id, game_type, challenge_data,
                 opponent_challenge_data)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                game_id, actor, friend_id, game_type,
                json.dumps(challenge, separators=(",", ":")),
                json.dumps(opponent_challenge, separators=(",", ":")),
            ),
        )
    return game_id


def _participant_session(connection, actor, game_id):
    if type(game_id) is not str or not game_id.strip():
        raise FriendGameError("A valid game session is required.")
    row = connection.execute(
        """
        SELECT id, challenger_id, opponent_id, game_type, status,
               challenge_data, challenger_score, opponent_score, created_at,
               opponent_challenge_data
        FROM friend_game_sessions
        WHERE id = ? AND (challenger_id = ? OR opponent_id = ?)
        """,
        (game_id, actor, actor),
    ).fetchone()
    if row is None:
        raise FriendGameError("This game session is unavailable.")
    return row


def _challenge_data_for_actor(row, actor):
    """Return only this participant's challenge; reject legacy shared sessions."""
    challenge_data = row[5] if actor == row[1] else row[9]
    if not challenge_data:
        raise FriendGameError(
            "This older game challenge must be restarted before you can play."
        )
    return challenge_data


def get_game_session(connection, context, game_id):
    actor = _actor_id(context)
    _require_active_user(connection, actor)
    row = _participant_session(connection, actor, game_id)
    other = row[2] if actor == row[1] else row[1]
    _require_active_user(connection, other)
    _require_friendship(connection, actor, other)
    return {
        "id": row[0],
        "challenger_id": row[1],
        "opponent_id": row[2],
        "game_type": row[3],
        "status": row[4],
        "challenge": (
            None
            if actor == row[2] and row[4] == "pending"
            else json.loads(_challenge_data_for_actor(row, actor))
        ),
        "my_score": row[6] if actor == row[1] else row[7],
        "friend_score": row[7] if actor == row[1] else row[6],
        "created_at": row[8],
    }



def list_game_sessions(connection, context, status=None):
    actor = _actor_id(context)
    _require_active_user(connection, actor)
    allowed = (None, "pending", "active", "completed", "declined")
    if status not in allowed:
        raise FriendGameError("This game status filter is not available.")
    query = """
        SELECT id, challenger_id, opponent_id, game_type, status,
               challenger_score, opponent_score, created_at
        FROM friend_game_sessions
        WHERE (challenger_id = ? OR opponent_id = ?)
    """
    parameters = [actor, actor]
    if status is not None:
        query += " AND status = ?"
        parameters.append(status)
    query += " ORDER BY created_at DESC, id"
    rows = connection.execute(query, parameters).fetchall()
    sessions = []
    for row in rows:
        other = row[2] if actor == row[1] else row[1]
        try:
            _require_active_user(connection, other)
            _require_friendship(connection, actor, other)
        except FriendGameError:
            continue
        sessions.append({
            "id": row[0],
            "challenger_id": row[1],
            "opponent_id": row[2],
            "game_type": row[3],
            "status": row[4],
            "my_score": row[5] if actor == row[1] else row[6],
            "friend_score": row[6] if actor == row[1] else row[5],
            "created_at": row[7],
        })
    return sessions


def accept_game_challenge(connection, context, game_id):
    actor = _actor_id(context)
    with _write_transaction(connection):
        _require_active_user(connection, actor)
        row = _participant_session(connection, actor, game_id)
        if row[2] != actor or row[4] != "pending":
            raise FriendGameError("This incoming game challenge is unavailable.")
        _require_active_user(connection, row[1])
        _require_friendship(connection, actor, row[1])
        _challenge_data_for_actor(row, actor)
        connection.execute(
            """
            UPDATE friend_game_sessions
            SET status = 'active', updated_at = CURRENT_TIMESTAMP
            WHERE id = ? AND opponent_id = ? AND status = 'pending'
            """,
            (game_id, actor),
        )
    return True


def decline_game_challenge(connection, context, game_id):
    actor = _actor_id(context)
    with _write_transaction(connection):
        _require_active_user(connection, actor)
        row = _participant_session(connection, actor, game_id)
        if row[2] != actor or row[4] != "pending":
            raise FriendGameError("This incoming game challenge is unavailable.")
        connection.execute(
            """
            UPDATE friend_game_sessions
            SET status = 'declined', updated_at = CURRENT_TIMESTAMP
            WHERE id = ? AND opponent_id = ? AND status = 'pending'
            """,
            (game_id, actor),
        )
    return True


def submit_game_answer(connection, context, game_id, answer):
    actor = _actor_id(context)
    with _write_transaction(connection):
        _require_active_user(connection, actor)
        row = _participant_session(connection, actor, game_id)
        other = row[2] if actor == row[1] else row[1]
        _require_active_user(connection, other)
        _require_friendship(connection, actor, other)
        if row[4] != "active":
            raise FriendGameError("This game is not accepting answers.")
        if actor == row[1]:
            score_column = "challenger_score"
        elif actor == row[2]:
            score_column = "opponent_score"
        else:
            raise FriendGameError("This game session is unavailable.")

        if row[3] == "memory_sequence":
            if type(answer) is not str or len(answer) != 6 or not answer.isascii() or not answer.isdigit():
                raise FriendGameError("Enter a six-digit sequence.")
            target = json.loads(_challenge_data_for_actor(row, actor))["sequence"]
            score = sum(1 for expected, actual in zip(target, answer) if expected == actual)
        elif row[3] == "attention_search":
            if type(answer) is not int or answer < 0 or answer > 3:
                raise FriendGameError("Choose one of the four available positions.")
            target = json.loads(_challenge_data_for_actor(row, actor))["target_index"]
            score = 1 if answer == target else 0
        else:
            raise FriendGameError("This mini-game is not available.")

        if row[6] is not None and score_column == "challenger_score":
            raise FriendGameError("Your answer has already been submitted.")
        if row[7] is not None and score_column == "opponent_score":
            raise FriendGameError("Your answer has already been submitted.")

        connection.execute(
            f"""
            UPDATE friend_game_sessions
            SET {score_column} = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (score, game_id),
        )
        updated = connection.execute(
            """
            SELECT challenger_score, opponent_score
            FROM friend_game_sessions WHERE id = ?
            """,
            (game_id,),
        ).fetchone()
        if updated[0] is not None and updated[1] is not None:
            connection.execute(
                """
                UPDATE friend_game_sessions
                SET status = 'completed', updated_at = CURRENT_TIMESTAMP
                WHERE id = ? AND status = 'active'
                """,
                (game_id,),
            )
    return score
