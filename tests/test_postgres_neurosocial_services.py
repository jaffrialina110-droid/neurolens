"""Contract tests for the PostgreSQL NeuroSocial service seam."""

import unittest
from unittest.mock import Mock, patch

from modules.authenticated_context import from_server_current_user, is_verified_postgres_context
from modules.postgres_neurosocial_services import PostgresNeuroSocialServices\nfrom modules.postgres_neurosocial_identity import resolve_neurosocial_context


def trusted_context():
    return from_server_current_user(
        lambda: {
            "id": "synthetic-user-a",
            "username": "synthetic_a",
            "email": "synthetic-a@example.test",
            "display_name": "Synthetic A",
            "role": "user",
        }
    )


class PostgresNeuroSocialServicesTests(unittest.TestCase):
    def setUp(self):
        self.connection = Mock()
        self.friends = Mock()
        self.games = Mock()
        self.friend_patch = patch(
            "modules.postgres_neurosocial_services.PostgresFriendRepository",
            return_value=self.friends,
        )
        self.game_patch = patch(
            "modules.postgres_neurosocial_services.PostgresFriendGameRepository",
            return_value=self.games,
        )
        self.friend_patch.start()
        self.game_patch.start()
        self.addCleanup(self.friend_patch.stop)
        self.addCleanup(self.game_patch.stop)
        self.services = PostgresNeuroSocialServices(self.connection)
        self.context = trusted_context()

    def test_requires_connection_with_execute(self):
        with self.assertRaises(ValueError):
            PostgresNeuroSocialServices(object())

    def test_binds_both_repositories_to_the_same_supplied_connection(self):
        from modules.postgres_neurosocial_services import (
            PostgresFriendRepository,
            PostgresFriendGameRepository,
        )
        PostgresFriendRepository.assert_called_once_with(self.connection)
        PostgresFriendGameRepository.assert_called_once_with(self.connection)

    def test_resolve_account_id_uses_explicit_identity_link(self):
        self.connection.execute.return_value.fetchone.return_value = ("pg-account-a",)
        self.assertEqual(self.services.resolve_account_id(self.context), "pg-account-a")
        sql, params = self.connection.execute.call_args.args
        self.assertIn("neurosocial_identity_links", sql)
        self.assertEqual(params, ("legacy_app", "synthetic-user-a"))

    def test_account_label_uses_postgres_parameter_binding_and_active_scope(self):
        self.connection.execute.return_value.fetchone.return_value = (
            "synthetic_a", "Synthetic A"
        )
        self.assertEqual(self.services.account_label(self.context, "synthetic-user-a"), "Synthetic A")
        sql, params = self.connection.execute.call_args.args
        self.assertIn("id = %s AND active IS TRUE", sql)
        self.assertEqual(params, ("synthetic-user-a",))

    def test_account_label_rejects_unverified_context_before_query(self):
        with self.assertRaises(ValueError):
            self.services.account_label({"legacy_user_id": "forged"}, "synthetic-user-b")
        self.connection.execute.assert_not_called()

    def test_missing_account_has_non_enumerating_label(self):
        self.connection.execute.return_value.fetchone.return_value = None
        self.assertEqual(
            self.services.account_label(self.context, "missing-user"),
            "Unavailable account",
        )

    def test_friend_operations_delegate_without_rewriting_identity(self):
        self.friends.list_friends.return_value = [("synthetic-user-b",)]
        self.assertEqual(
            self.services.list_friends(self.context),
            [("synthetic-user-b",)],
        )
        self.friends.list_friends.assert_called_once_with(self.context)

    def test_game_operations_delegate_to_postgres_game_repository(self):
        self.games.submit_answer.return_value = 5
        self.assertEqual(
            self.services.submit_game_answer(
                self.context, "synthetic-game-id", "123456"
            ),
            5,
        )
        self.games.submit_answer.assert_called_once_with(
            self.context, "synthetic-game-id", "123456"
        )

    def test_service_layer_does_not_commit_or_close_caller_connection(self):
        self.friends.list_friends.return_value = []
        self.services.list_friends(self.context)
        self.connection.commit.assert_not_called()
        self.connection.rollback.assert_not_called()
        self.connection.close.assert_not_called()


if __name__ == "__main__":
    unittest.main()
