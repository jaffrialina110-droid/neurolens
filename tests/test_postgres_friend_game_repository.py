"""Security contract tests for PostgreSQL friend mini-game repository."""
import unittest
from unittest.mock import Mock
from modules.authenticated_context import AuthenticatedLegacyContext, PostgresAuthenticatedContext, from_server_current_user
from modules.postgres_neurosocial_identity import resolve_neurosocial_context
from modules.postgres_friend_game_repository import PostgresFriendGameError, PostgresFriendGameRepository


def mapped_context(connection):
    connection.execute.return_value.fetchone.return_value = ("account-a",)
    legacy = from_server_current_user(lambda: {"id":"legacy-a","username":"a","email":"a@example.test","display_name":"A","role":"user"})
    return resolve_neurosocial_context(connection, legacy)


class PostgresFriendGameRepositoryTests(unittest.TestCase):
    def setUp(self):
        self.connection = Mock()
        self.repository = PostgresFriendGameRepository(self.connection)

    def test_rejects_legacy_or_forged_context(self):
        direct = AuthenticatedLegacyContext("legacy-a","a","a@example.test","A","user")
        for context in (direct, PostgresAuthenticatedContext("account-a", "legacy-a"), {"postgres_user_id":"account-a"}):
            with self.assertRaises(PostgresFriendGameError):
                self.repository.create_challenge(context, "account-b", "memory_sequence")
        self.connection.execute.assert_not_called()

    def test_rejects_invalid_game_type(self):
        context = mapped_context(self.connection)
        with self.assertRaises(PostgresFriendGameError):
            self.repository.create_challenge(context, "account-b", "unknown")
        self.assertEqual(self.connection.execute.call_count, 1)

    def test_create_challenge_uses_mapped_accounts_and_private_payloads(self):
        context = mapped_context(self.connection)
        self.connection.execute.return_value.fetchall.return_value = [("account-a", True), ("account-b", True)]
        self.connection.execute.return_value.fetchone.return_value = (1,)
        game_id = self.repository.create_challenge(context, "account-b", "memory_sequence")
        self.assertTrue(game_id)
        calls = self.connection.execute.call_args_list
        self.assertIn("FOR UPDATE", calls[1].args[0])
        insert_sql, params = calls[-1].args
        self.assertIn("opponent_challenge_data", insert_sql)
        self.assertIn("%s::jsonb", insert_sql)
        self.assertNotEqual(params[4], params[5])

    def test_pending_challenge_payload_hidden_from_opponent(self):
        row = ("game-1","account-a","account-b","memory_sequence","pending",
               {"sequence":"123456","length":6},{"sequence":"654321","length":6},
               None,None,"2026-01-01T00:00:00Z")
        view = self.repository._session_view(row, "account-b", include_challenge=True)
        self.assertIsNone(view["challenge"])

    def test_requires_connection(self):
        with self.assertRaises(PostgresFriendGameError):
            PostgresFriendGameRepository(object())

    def test_active_session_view_exposes_only_each_participants_own_challenge(self):
        row = (
            "game-1", "account-a", "account-b", "memory_sequence", "active",
            {"sequence": "123456", "length": 6},
            {"sequence": "654321", "length": 6},
            None, None, "2026-01-01T00:00:00Z",
        )
        challenger_view = self.repository._session_view(row, "account-a", include_challenge=True)
        opponent_view = self.repository._session_view(row, "account-b", include_challenge=True)
        self.assertEqual(challenger_view["challenge"], {"sequence": "123456", "length": 6})
        self.assertEqual(opponent_view["challenge"], {"sequence": "654321", "length": 6})
        self.assertNotEqual(challenger_view["challenge"]["sequence"], opponent_view["challenge"]["sequence"])

    def test_non_participant_cannot_read_session_view_or_scores(self):
        row = (
            "game-1", "account-a", "account-b", "memory_sequence", "active",
            {"sequence": "123456", "length": 6},
            {"sequence": "654321", "length": 6},
            4, 2, "2026-01-01T00:00:00Z",
        )
        with self.assertRaises(PostgresFriendGameError):
            self.repository._session_view(row, "account-outsider")
        with self.assertRaises(PostgresFriendGameError):
            self.repository._session_view(row, "account-outsider", include_challenge=True)

    def test_challenger_cannot_accept_or_decline_own_outgoing_challenge(self):
        context = mapped_context(self.connection)
        row = (
            "game-1", "account-a", "account-b", "memory_sequence", "pending",
            {"sequence": "123456", "length": 6},
            {"sequence": "654321", "length": 6},
            None, None, "2026-01-01T00:00:00Z",
        )
        self.repository._locked_participant_session = Mock(return_value=(row, "account-b"))
        with self.assertRaises(PostgresFriendGameError):
            self.repository.accept_challenge(context, "game-1")
        with self.assertRaises(PostgresFriendGameError):
            self.repository.decline_challenge(context, "game-1")
        self.repository._locked_participant_session.assert_any_call("account-a", "game-1")

    def test_duplicate_answer_is_rejected_without_database_update(self):
        context = mapped_context(self.connection)
        row = (
            "game-1", "account-a", "account-b", "memory_sequence", "active",
            {"sequence": "123456", "length": 6},
            {"sequence": "654321", "length": 6},
            4, None, "2026-01-01T00:00:00Z",
        )
        self.repository._locked_participant_session = Mock(return_value=(row, "account-b"))
        self.connection.execute.reset_mock()
        with self.assertRaisesRegex(PostgresFriendGameError, "already been submitted"):
            self.repository.submit_answer(context, "game-1", "123456")
        self.connection.execute.assert_not_called()


if __name__ == "__main__":
    unittest.main()
