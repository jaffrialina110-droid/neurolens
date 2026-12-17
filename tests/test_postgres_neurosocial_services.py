"""Contract tests for the PostgreSQL NeuroSocial service seam."""
import unittest
from unittest.mock import Mock, patch
from modules.authenticated_context import from_server_current_user, is_verified_postgres_context
from modules.postgres_neurosocial_services import PostgresNeuroSocialServices

def trusted_context():
    return from_server_current_user(lambda: {"id":"legacy-user-a","username":"member_a","email":"a@example.test","display_name":"Member A","role":"user"})

class PostgresNeuroSocialServicesTests(unittest.TestCase):
    def setUp(self):
        self.connection = Mock()
        self.connection.execute.return_value.fetchone.return_value = ("pg-account-a",)
        self.friends, self.games = Mock(), Mock()
        self.friend_patch = patch("modules.postgres_neurosocial_services.PostgresFriendRepository", return_value=self.friends)
        self.game_patch = patch("modules.postgres_neurosocial_services.PostgresFriendGameRepository", return_value=self.games)
        self.friend_patch.start(); self.game_patch.start()
        self.addCleanup(self.friend_patch.stop); self.addCleanup(self.game_patch.stop)
        self.services = PostgresNeuroSocialServices(self.connection)
        self.context = trusted_context()

    def test_requires_connection(self):
        with self.assertRaises(ValueError):
            PostgresNeuroSocialServices(object())

    def test_repositories_share_supplied_connection(self):
        from modules.postgres_neurosocial_services import PostgresFriendRepository, PostgresFriendGameRepository
        PostgresFriendRepository.assert_called_once_with(self.connection)
        PostgresFriendGameRepository.assert_called_once_with(self.connection)

    def test_friend_operation_receives_mapped_context(self):
        self.friends.list_friends.return_value = [("pg-account-b",)]
        self.assertEqual(self.services.list_friends(self.context), [("pg-account-b",)])
        mapped = self.friends.list_friends.call_args.args[0]
        self.assertTrue(is_verified_postgres_context(mapped))
        self.assertEqual(mapped.postgres_user_id, "pg-account-a")

    def test_revoked_identity_link_blocks_service_before_repository_call(self):
        # Simulate the mapping being revoked after a previous successful request.
        self.connection.execute.return_value.fetchone.return_value = None
        with self.assertRaises(ValueError):
            self.services.list_friends(self.context)
        self.friends.list_friends.assert_not_called()
        self.games.list_sessions.assert_not_called()

    def test_successful_request_then_account_deactivation_or_link_revocation_fails_closed(self):
        # First request resolves the active link/account; the next request sees
        # the joined identity/account no longer eligible (revoked link or inactive account).
        self.connection.execute.side_effect = [
            Mock(fetchone=Mock(return_value=("pg-account-a",))),
            Mock(fetchone=Mock(return_value=None)),
        ]
        self.friends.list_friends.return_value = [("pg-account-b",)]

        self.assertEqual(self.services.list_friends(self.context), [("pg-account-b",)])
        first_context = self.friends.list_friends.call_args.args[0]
        self.assertTrue(is_verified_postgres_context(first_context))
        self.assertEqual(first_context.postgres_user_id, "pg-account-a")

        with self.assertRaises(ValueError):
            self.services.list_friends(self.context)

        self.friends.list_friends.assert_called_once()
        identity_sql = self.connection.execute.call_args_list[1].args[0]
        self.assertIn("link.status = 'active'", identity_sql)
        self.assertIn("account.active IS TRUE", identity_sql)
        self.assertIn("JOIN users AS account", identity_sql)

    def test_mute_operations_receive_mapped_context(self):
        self.friends.mute_user.return_value = True
        self.friends.unmute_user.return_value = True
        self.friends.list_muted_users.return_value = [("pg-account-b",)]

        self.assertTrue(self.services.mute_user(self.context, "pg-account-b"))
        mute_context = self.friends.mute_user.call_args.args[0]
        self.assertTrue(is_verified_postgres_context(mute_context))
        self.assertEqual(mute_context.postgres_user_id, "pg-account-a")

        self.assertTrue(self.services.unmute_user(self.context, "pg-account-b"))
        unmute_context = self.friends.unmute_user.call_args.args[0]
        self.assertTrue(is_verified_postgres_context(unmute_context))
        self.assertEqual(unmute_context.postgres_user_id, "pg-account-a")

        self.assertEqual(self.services.list_muted_users(self.context), [("pg-account-b",)])
        list_context = self.friends.list_muted_users.call_args.args[0]
        self.assertTrue(is_verified_postgres_context(list_context))
        self.assertEqual(list_context.postgres_user_id, "pg-account-a")

    def test_game_operation_receives_mapped_context(self):
        self.games.submit_answer.return_value = 5
        self.assertEqual(self.services.submit_game_answer(self.context, "game-a", "123456"), 5)
        mapped = self.games.submit_answer.call_args.args[0]
        self.assertTrue(is_verified_postgres_context(mapped))
        self.assertEqual(mapped.postgres_user_id, "pg-account-a")

    def test_account_label_checks_link_and_binds_target(self):
        self.connection.execute.side_effect = [
            Mock(fetchone=Mock(return_value=("pg-account-a",))),
            Mock(fetchone=Mock(return_value=("member_b", "Member B"))),
        ]
        self.assertEqual(self.services.account_label(self.context, "pg-account-b"), "Member B")
        self.assertIn("neurosocial_identity_links", self.connection.execute.call_args_list[0].args[0])
        sql, params = self.connection.execute.call_args_list[1].args
        self.assertIn("account.id = %s", sql)
        self.assertIn("FROM friendships AS friendship", sql)
        self.assertIn("FROM friend_requests AS request", sql)
        self.assertEqual(params, ("pg-account-b", "pg-account-a", "pg-account-a", "pg-account-a", "pg-account-a", "pg-account-a", "pg-account-a", "pg-account-a"))

    def test_account_label_hides_unrelated_and_blocked_accounts(self):
        self.connection.execute.side_effect = [
            Mock(fetchone=Mock(return_value=("pg-account-a",))),
            Mock(fetchone=Mock(return_value=None)),
        ]
        self.assertEqual(self.services.account_label(self.context, "pg-account-c"), "Unavailable account")
        sql, params = self.connection.execute.call_args_list[1].args
        self.assertIn("FROM friendships AS friendship", sql)
        self.assertIn("FROM friend_requests AS request", sql)
        self.assertIn("AND NOT EXISTS", sql)
        self.assertIn("FROM friend_blocks AS block", sql)
        self.assertEqual(params, ("pg-account-c", "pg-account-a", "pg-account-a", "pg-account-a", "pg-account-a", "pg-account-a", "pg-account-a", "pg-account-a"))

    def test_account_label_rejects_unverified_context(self):
        with self.assertRaises(ValueError):
            self.services.account_label({"legacy_user_id":"forged"}, "pg-account-b")
        self.connection.execute.assert_not_called()

    def test_service_does_not_manage_connection_lifecycle(self):
        self.friends.list_friends.return_value = []
        self.services.list_friends(self.context)
        self.connection.commit.assert_not_called()
        self.connection.rollback.assert_not_called()
        self.connection.close.assert_not_called()

if __name__ == "__main__":
    unittest.main()
