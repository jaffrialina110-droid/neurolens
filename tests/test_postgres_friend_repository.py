"""Security contract tests for the isolated PostgreSQL friend repository."""
import unittest
from unittest.mock import Mock
from modules.authenticated_context import AuthenticatedLegacyContext, PostgresAuthenticatedContext, from_server_current_user
from modules.postgres_neurosocial_identity import resolve_neurosocial_context
from modules.postgres_friend_repository import PostgresFriendRepository, PostgresFriendRepositoryError

def mapped_context(connection):
    connection.execute.return_value.fetchone.return_value = ("account-a",)
    legacy = from_server_current_user(lambda: {"id":"legacy-a","username":"a","email":"a@example.test","display_name":"A","role":"user"})
    return resolve_neurosocial_context(connection, legacy)

class PostgresFriendRepositoryTests(unittest.TestCase):
    def setUp(self):
        self.connection = Mock()
        self.repository = PostgresFriendRepository(self.connection)

    def test_rejects_legacy_and_browser_context(self):
        direct = AuthenticatedLegacyContext("legacy-a","a","a@example.test","A","user")
        for context in (direct, PostgresAuthenticatedContext("account-a", "legacy-a"), {"legacy_user_id":"legacy-a"}):
            with self.assertRaises(PostgresFriendRepositoryError):
                self.repository.send_friend_request(context, "account-b")
        self.connection.execute.assert_not_called()

    def test_rejects_self_request_after_mapping(self):
        context = mapped_context(self.connection)
        with self.assertRaises(PostgresFriendRepositoryError):
            self.repository.send_friend_request(context, "account-a")
        self.assertEqual(self.connection.execute.call_count, 1)

    def test_database_actor_is_mapped_postgres_id(self):
        context = mapped_context(self.connection)
        self.connection.execute.return_value.fetchall.return_value = [("account-a", True), ("account-b", True)]
        self.connection.execute.return_value.fetchone.return_value = (0,)
        with self.assertRaises(PostgresFriendRepositoryError):
            self.repository.send_friend_request(context, "account-b")
        lock_sql, lock_params = self.connection.execute.call_args_list[1].args
        self.assertIn("FOR UPDATE", lock_sql)
        self.assertEqual(set(lock_params[0]), {"account-a", "account-b"})

    def test_requires_connection(self):
        with self.assertRaises(PostgresFriendRepositoryError):
            PostgresFriendRepository(object())

if __name__ == "__main__":
    unittest.main()
