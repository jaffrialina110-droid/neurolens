"""Tests for the isolated, non-clinical friend mini-game service."""

import sqlite3
import unittest
from unittest.mock import patch

from modules.authenticated_context import AuthenticatedLegacyContext, from_server_current_user
from modules.legacy_friend_store import (
    accept_friend_request,
    block_user,
    init_friend_schema,
    send_friend_request,
    remove_friend,
)
from modules.friend_minigames import (
    FriendGameError,
    accept_game_challenge,
    create_game_challenge,
    decline_game_challenge,
    get_game_session,
    init_friend_game_schema,
    list_game_sessions,
    submit_game_answer,
)


class FriendMiniGameTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.execute(
            """
            CREATE TABLE users (
                id TEXT PRIMARY KEY,
                active INTEGER NOT NULL DEFAULT 1
            )
            """
        )
        self.db.executemany(
            "INSERT INTO users(id, active) VALUES (?, 1)",
            [("a",), ("b",), ("c",)],
        )
        self.db.commit()
        init_friend_schema(self.db)
        self.a = from_server_current_user(lambda: {
            "id": "a", "username": "a", "email": "a@example.test",
            "display_name": "A", "role": "user",
        })
        self.b = from_server_current_user(lambda: {
            "id": "b", "username": "b", "email": "b@example.test",
            "display_name": "B", "role": "user",
        })
        self.c = from_server_current_user(lambda: {
            "id": "c", "username": "c", "email": "c@example.test",
            "display_name": "C", "role": "user",
        })
        send_friend_request(self.db, self.a, "b", "friend-ab")
        accept_friend_request(self.db, self.b, "friend-ab")
        init_friend_game_schema(self.db)

    def tearDown(self):
        self.db.close()

    def test_each_friend_receives_a_private_independent_challenge(self):
        with patch(
            "modules.friend_minigames._new_challenge",
            side_effect=[
                {"sequence": "123456", "length": 6},
                {"sequence": "654321", "length": 6},
            ],
        ):
            game_id = create_game_challenge(
                self.db, self.a, "b", "memory_sequence"
            )
        challenger_view = get_game_session(self.db, self.a, game_id)
        opponent_view = get_game_session(self.db, self.b, game_id)
        self.assertEqual(challenger_view["challenge"]["sequence"], "123456")
        self.assertIsNone(opponent_view["challenge"])
        accept_game_challenge(self.db, self.b, game_id)
        accepted_opponent_view = get_game_session(self.db, self.b, game_id)
        self.assertEqual(accepted_opponent_view["challenge"]["sequence"], "654321")
        self.assertEqual(
            submit_game_answer(self.db, self.a, game_id, "123456"), 6
        )
        self.assertEqual(
            submit_game_answer(self.db, self.b, game_id, "654321"), 6
        )

    def test_accept_rejects_challenge_when_challenger_was_deactivated(self):
        game_id = create_game_challenge(self.db, self.a, "b", "memory_sequence")
        self.db.execute("UPDATE users SET active = 0 WHERE id = 'a'")
        self.db.commit()

        with self.assertRaises(FriendGameError):
            accept_game_challenge(self.db, self.b, game_id)

        self.assertEqual(
            self.db.execute(
                "SELECT status FROM friend_game_sessions WHERE id = ?",
                (game_id,),
            ).fetchone()[0],
            "pending",
        )

    def test_existing_game_access_is_revoked_when_friend_becomes_inactive(self):
        game_id = create_game_challenge(self.db, self.a, "b", "memory_sequence")
        accept_game_challenge(self.db, self.b, game_id)
        self.db.execute("UPDATE users SET active = 0 WHERE id = 'b'")
        self.db.commit()

        with self.assertRaises(FriendGameError):
            get_game_session(self.db, self.a, game_id)
        with self.assertRaises(FriendGameError):
            submit_game_answer(self.db, self.a, game_id, "123456")

    def test_game_list_hides_sessions_when_other_account_is_inactive(self):
        game_id = create_game_challenge(self.db, self.a, "b", "memory_sequence")
        self.assertEqual(len(list_game_sessions(self.db, self.a)), 1)

        self.db.execute("UPDATE users SET active = 0 WHERE id = 'b'")
        self.db.commit()

        self.assertEqual(list_game_sessions(self.db, self.a), [])

    def test_directly_constructed_context_is_rejected_by_game_service(self):
        forged = AuthenticatedLegacyContext("a", "a", "a@example.test", "A", "user")
        with self.assertRaises(FriendGameError):
            create_game_challenge(self.db, forged, "b", "memory_sequence")

    def test_only_confirmed_friends_can_create_challenges(self):
        with self.assertRaises(FriendGameError):
            create_game_challenge(self.db, self.a, "c", "memory_sequence")
        with self.assertRaises(FriendGameError):
            create_game_challenge(self.db, self.a, "b", "unknown")
        with self.assertRaises(FriendGameError):
            create_game_challenge(self.db, self.a, "a", "memory_sequence")

    def test_opponent_must_accept_before_answers_are_allowed(self):
        game_id = create_game_challenge(self.db, self.a, "b", "memory_sequence")
        with self.assertRaises(FriendGameError):
            submit_game_answer(self.db, self.a, game_id, "000000")
        with self.assertRaises(FriendGameError):
            accept_game_challenge(self.db, self.a, game_id)
        accept_game_challenge(self.db, self.b, game_id)
        self.assertEqual(get_game_session(self.db, self.a, game_id)["status"], "active")

    def test_memory_sequence_scores_are_computed_server_side(self):
        game_id = create_game_challenge(self.db, self.a, "b", "memory_sequence")
        a_challenge = get_game_session(self.db, self.a, game_id)["challenge"]
        self.assertIsNone(get_game_session(self.db, self.b, game_id)["challenge"])
        accept_game_challenge(self.db, self.b, game_id)
        b_challenge = get_game_session(self.db, self.b, game_id)["challenge"]
        a_sequence = a_challenge["sequence"]
        b_sequence = b_challenge["sequence"]
        self.assertEqual(submit_game_answer(self.db, self.a, game_id, a_sequence), 6)
        wrong = "".join("9" if digit != "9" else "8" for digit in b_sequence)
        self.assertEqual(submit_game_answer(self.db, self.b, game_id, wrong), 0)
        a_view = get_game_session(self.db, self.a, game_id)
        b_view = get_game_session(self.db, self.b, game_id)
        self.assertEqual(a_view["status"], "completed")
        self.assertEqual((a_view["my_score"], a_view["friend_score"]), (6, 0))
        self.assertEqual((b_view["my_score"], b_view["friend_score"]), (0, 6))

    def test_attention_search_answer_is_validated_and_scored(self):
        game_id = create_game_challenge(self.db, self.a, "b", "attention_search")
        a_challenge = get_game_session(self.db, self.a, game_id)["challenge"]
        self.assertIsNone(get_game_session(self.db, self.b, game_id)["challenge"])
        accept_game_challenge(self.db, self.b, game_id)
        b_challenge = get_game_session(self.db, self.b, game_id)["challenge"]
        a_target = a_challenge["target_index"]
        b_target = b_challenge["target_index"]
        self.assertEqual(a_challenge["target_symbol"], "◆")
        self.assertEqual(a_challenge["symbols"][a_target], a_challenge["target_symbol"])
        self.assertEqual(b_challenge["symbols"][b_target], b_challenge["target_symbol"])
        with self.assertRaises(FriendGameError):
            submit_game_answer(self.db, self.a, game_id, True)
        self.assertEqual(submit_game_answer(self.db, self.a, game_id, a_target), 1)
        self.assertEqual(submit_game_answer(self.db, self.b, game_id, (b_target + 1) % 4), 0)
        self.assertEqual(get_game_session(self.db, self.a, game_id)["status"], "completed")

    def test_legacy_shared_challenge_fails_closed_for_opponent(self):
        game_id = create_game_challenge(self.db, self.a, "b", "memory_sequence")
        self.db.execute(
            "UPDATE friend_game_sessions SET opponent_challenge_data = NULL WHERE id = ?",
            (game_id,),
        )
        self.db.commit()
        with self.assertRaisesRegex(FriendGameError, "must be restarted"):
            accept_game_challenge(self.db, self.b, game_id)
        self.db.execute(
            "UPDATE friend_game_sessions SET status = 'active' WHERE id = ?",
            (game_id,),
        )
        self.db.commit()
        with self.assertRaisesRegex(FriendGameError, "must be restarted"):
            get_game_session(self.db, self.b, game_id)
        with self.assertRaisesRegex(FriendGameError, "must be restarted"):
            submit_game_answer(self.db, self.b, game_id, "123456")

    def test_only_participants_can_read_or_submit(self):
        game_id = create_game_challenge(self.db, self.a, "b", "attention_search")
        with self.assertRaises(FriendGameError):
            get_game_session(self.db, self.c, game_id)
        with self.assertRaises(FriendGameError):
            submit_game_answer(self.db, self.c, game_id, 0)

    def test_only_opponent_can_decline_pending_challenge(self):
        game_id = create_game_challenge(self.db, self.a, "b", "attention_search")
        with self.assertRaises(FriendGameError):
            decline_game_challenge(self.db, self.a, game_id)
        decline_game_challenge(self.db, self.b, game_id)
        self.assertEqual(get_game_session(self.db, self.a, game_id)["status"], "declined")
        with self.assertRaises(FriendGameError):
            accept_game_challenge(self.db, self.b, game_id)

    def test_answer_can_only_be_submitted_once_per_player(self):
        game_id = create_game_challenge(self.db, self.a, "b", "attention_search")
        target = get_game_session(self.db, self.a, game_id)["challenge"]["target_index"]
        accept_game_challenge(self.db, self.b, game_id)
        submit_game_answer(self.db, self.a, game_id, target)
        with self.assertRaises(FriendGameError):
            submit_game_answer(self.db, self.a, game_id, target)

    def test_game_list_is_account_scoped_and_status_filtered(self):
        first = create_game_challenge(self.db, self.a, "b", "memory_sequence")
        second = create_game_challenge(self.db, self.b, "a", "attention_search")
        self.assertEqual(len(list_game_sessions(self.db, self.a, "pending")), 2)
        self.assertEqual(list_game_sessions(self.db, self.c), [])
        with self.assertRaises(FriendGameError):
            list_game_sessions(self.db, self.a, "all")
        self.assertNotEqual(first, second)

    def test_block_record_alone_revokes_game_access_even_if_friendship_row_remains(self):
        game_id = create_game_challenge(self.db, self.a, "b", "memory_sequence")
        accept_game_challenge(self.db, self.b, game_id)

        # Simulate inconsistent legacy data: a block exists but an old
        # friendship row was not removed by an earlier application version.
        self.db.execute(
            "INSERT INTO friend_blocks(blocker_id, blocked_id) VALUES ('b', 'a')"
        )
        self.db.commit()

        self.assertEqual(list_game_sessions(self.db, self.a), [])
        with self.assertRaises(FriendGameError):
            get_game_session(self.db, self.a, game_id)
        with self.assertRaises(FriendGameError):
            submit_game_answer(self.db, self.a, game_id, "123456")
        with self.assertRaises(FriendGameError):
            create_game_challenge(self.db, self.a, "b", "attention_search")

    def test_blocking_friend_revokes_pending_challenge_acceptance(self):
        game_id = create_game_challenge(self.db, self.a, "b", "attention_search")

        block_user(self.db, self.b, "a")

        self.assertEqual(list_game_sessions(self.db, self.b), [])
        with self.assertRaises(FriendGameError):
            accept_game_challenge(self.db, self.b, game_id)
        with self.assertRaises(FriendGameError):
            get_game_session(self.db, self.b, game_id)

    def test_blocked_accounts_cannot_start_new_friend_game_challenges(self):
        block_user(self.db, self.b, "a")

        with self.assertRaises(FriendGameError):
            create_game_challenge(self.db, self.a, "b", "memory_sequence")
        with self.assertRaises(FriendGameError):
            create_game_challenge(self.db, self.b, "a", "attention_search")

    def test_blocking_friend_revokes_existing_game_session_access(self):
        game_id = create_game_challenge(self.db, self.a, "b", "memory_sequence")
        accept_game_challenge(self.db, self.b, game_id)

        block_user(self.db, self.b, "a")

        self.assertEqual(list_game_sessions(self.db, self.a), [])
        with self.assertRaises(FriendGameError):
            get_game_session(self.db, self.a, game_id)
        with self.assertRaises(FriendGameError):
            submit_game_answer(self.db, self.a, game_id, "123456")

    def test_removing_friend_revokes_existing_game_session_access(self):
        game_id = create_game_challenge(self.db, self.a, "b", "memory_sequence")
        remove_friend(self.db, self.a, "b")
        with self.assertRaises(FriendGameError):
            get_game_session(self.db, self.a, game_id)
        with self.assertRaises(FriendGameError):
            accept_game_challenge(self.db, self.b, game_id)

    def test_client_supplied_identity_dictionary_is_rejected(self):
        with self.assertRaises(FriendGameError):
            create_game_challenge(self.db, {"legacy_user_id": "a"}, "b", "memory_sequence")


if __name__ == "__main__":
    unittest.main()
