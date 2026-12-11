"""Security contract tests for PostgreSQL friend mini-game repository."""

import unittest
from unittest.mock import Mock

from modules.authenticated_context import AuthenticatedLegacyContext, from_server_current_user\nfrom modules.postgres_neurosocial_identity import resolve_neurosocial_context
from modules.postgres_friend_game_repository import (
    PostgresFriendGameError,
    PostgresFriendGameRepository,
)


def verified_context(account_id="account-a"):
    return from_server_current_user(lambda: {
        "id": account_id,
        "username": account_id,
        "email": account_id + "@example.test",
        "display_name": account_id,
        "role": "user",
    })


class PostgresFriendGameRepositoryTests(unittest.TestCase):
    def setUp(self):
        self.connection = Mock()
        self.repository = PostgresFriendGameRepository(self.connection)

    def test_rejects_unverified_context_before_database_access(self):
        context = AuthenticatedLegacyContext(
            legacy_user_id="account-a", username="a", email="a@example.test",
            display_name="A", role="user",
        )
        with self.assertRaises(PostgresFriendGameError):
            self.repository.create_challenge(context, "account-b", "memory_sequence")
        self.connection.execute.assert_not_called()

    def test_rejects_invalid_game_type_before_database_access(self):
        with self.assertRaises(PostgresFriendGameError):
            self.repository.create_challenge(verified_context(self.connection), "account-b", "unknown")
        self.connection.execute.assert_not_called()

    def test_create_challenge_uses_active_account_locks_and_private_payloads(self):
        self.connection.execute.return_value.fetchall.return_value = [
            ("account-a", True), ("account-b", True),
        ]
        self.connection.execute.return_value.fetchone.return_value = (1,)
        game_id = self.repository.create_challenge(
            verified_context(self.connection), "account-b", "memory_sequence"
        )
        self.assertTrue(game_id)
        calls = self.connection.execute.call_args_list
        self.assertIn("FOR UPDATE", calls[0].args[0])
        insert_sql, params = calls[-1].args
        self.assertIn("opponent_challenge_data", insert_sql)
        self.assertIn("%s::jsonb", insert_sql)
        self.assertNotEqual(params[4], params[5])

    def test_opponent_does_not_receive_pending_challenge_payload(self):
        row = (
            "game-1", "account-a", "account-b", "memory_sequence", "pending",
            {"sequence": "123456", "length": 6},
            {"sequence": "654321", "length": 6},
            None, None, "2026-01-01T00:00:00Z",
        )
        view = self.repository._session_view(row, "account-b", include_challenge=True)
        self.assertIsNone(view["challenge"])

    def test_participant_query_is_scoped_to_actor(self):
        self.connection.execute.return_value.fetchone.return_value = None
        with self.assertRaises(PostgresFriendGameError):
            self.repository.get_session(verified_context(), "game-1")
        sql, params = self.connection.execute.call_args.args
        self.assertIn("(challenger_id = %s OR opponent_id = %s)", sql)
        self.assertEqual(params, ("game-1", "account-a", "account-a"))

    def test_answer_validation_rejects_boolean_as_attention_position(self):
        self.connection.execute.return_value.fetchone.return_value = (
            "game-1", "account-a", "account-b", "attention_search", "active",
            {"symbols": ["●", "▲", "■", "◆"], "target_index": 2},
            {"symbols": ["●", "▲", "■", "◆"], "target_index": 1},
            None, None, "2026-01-01T00:00:00Z",
        )
        self.connection.execute.return_value.fetchall.return_value = [
            ("account-a", True), ("account-b", True),
        ]
        with self.assertRaises(PostgresFriendGameError):
            self.repository.submit_answer(verified_context(), "game-1", True)

    def test_all_expected_game_operations_exist(self):
        for name in (
            "create_challenge", "get_session", "list_sessions",
            "accept_challenge", "decline_challenge", "submit_answer",
        ):
            with self.subTest(name=name):
                self.assertTrue(callable(getattr(self.repository, name, None)))


if __name__ == "__main__":
    unittest.main()
