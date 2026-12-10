"""Contract tests for the isolated PostgreSQL friend repository."""

import unittest
from unittest.mock import Mock

from modules.authenticated_context import AuthenticatedLegacyContext, from_server_current_user
from modules.postgres_friend_repository import (
    PostgresFriendRepository,
    PostgresFriendRepositoryError,
)


class PostgresFriendRepositoryTests(unittest.TestCase):
    def setUp(self):
        self.connection = Mock()
        self.repository = PostgresFriendRepository(self.connection)

    def test_rejects_directly_constructed_context_before_database_access(self):
        context = AuthenticatedLegacyContext(
            legacy_user_id="account-a", username="a", email="a@example.test",
            display_name="A", role="user",
        )
        with self.assertRaises(PostgresFriendRepositoryError):
            self.repository.send_friend_request(context, "account-b")
        self.connection.execute.assert_not_called()

    def test_rejects_browser_like_identity_object_before_database_access(self):
        context = {"legacy_user_id": "account-a", "identity_source": "legacy_app"}
        with self.assertRaises(PostgresFriendRepositoryError):
            self.repository.accept_friend_request(context, "request-1")
        self.connection.execute.assert_not_called()

    def test_rejects_self_request_before_database_access(self):
        context = from_server_current_user(lambda: {
            "id": "account-a", "username": "a", "email": "a@example.test",
            "display_name": "A", "role": "user",
        })
        with self.assertRaises(PostgresFriendRepositoryError):
            self.repository.send_friend_request(context, "account-a")
        self.connection.execute.assert_not_called()

    def test_requires_connection_execute_method(self):
        with self.assertRaises(PostgresFriendRepositoryError):
            PostgresFriendRepository(object())

    def test_repository_uses_postgresql_locking_and_bound_parameters(self):
        context = from_server_current_user(lambda: {
            "id": "account-a", "username": "a", "email": "a@example.test",
            "display_name": "A", "role": "user",
        })
        self.connection.execute.return_value.fetchall.return_value = [
            ("account-a", True), ("account-b", True),
        ]
        self.connection.execute.return_value.fetchone.return_value = (0,)
        with self.assertRaises(PostgresFriendRepositoryError):
            self.repository.send_friend_request(context, "account-b")
        first_sql = self.connection.execute.call_args_list[0].args[0]
        self.assertIn("FOR UPDATE", first_sql)
        self.assertIn("ORDER BY id", first_sql)
        self.assertIn("ANY(%s)", first_sql)
        self.assertNotIn("account-a", first_sql)

    def test_recipient_scope_is_part_of_decline_update(self):
        context = from_server_current_user(lambda: {
            "id": "account-a", "username": "a", "email": "a@example.test",
            "display_name": "A", "role": "user",
        })
        self.connection.execute.return_value.fetchone.return_value = None
        with self.assertRaises(PostgresFriendRepositoryError):
            self.repository.decline_friend_request(context, "request-1")
        sql, params = self.connection.execute.call_args.args
        self.assertIn("recipient_id = %s", sql)
        self.assertIn("status = 'pending'", sql)
        self.assertEqual(params, ("request-1", "account-a"))


if __name__ == "__main__":
    unittest.main()
