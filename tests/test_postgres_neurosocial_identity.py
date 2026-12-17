"""Tests for verified legacy-to-NeuroSocial account resolution."""
import unittest
from unittest.mock import Mock
from modules.authenticated_context import from_server_current_user, is_verified_postgres_context
from modules.postgres_neurosocial_identity import NeuroSocialIdentityResolutionError, resolve_neurosocial_account_id, resolve_neurosocial_context

def trusted_context():
    return from_server_current_user(lambda: {"id":"legacy-user-42","username":"legacy_member","email":"legacy@example.test","display_name":"Legacy Member","role":"user"})

class NeuroSocialIdentityResolutionTests(unittest.TestCase):
    def setUp(self):
        self.connection = Mock()

    def test_active_explicit_link_resolves(self):
        self.connection.execute.return_value.fetchone.return_value = ("pg-account-a",)
        self.assertEqual(resolve_neurosocial_account_id(self.connection, trusted_context()), "pg-account-a")
        sql, params = self.connection.execute.call_args.args
        self.assertIn("link.identity_provider = %s", sql)
        self.assertIn("link.external_subject = %s", sql)
        self.assertIn("link.status = 'active'", sql)
        self.assertIn("account.active IS TRUE", sql)
        self.assertEqual(params, ("legacy_app", "legacy-user-42"))

    def test_issues_verified_mapped_context(self):
        self.connection.execute.return_value.fetchone.return_value = ("pg-account-a",)
        mapped = resolve_neurosocial_context(self.connection, trusted_context())
        self.assertTrue(is_verified_postgres_context(mapped))
        self.assertEqual(mapped.postgres_user_id, "pg-account-a")
        self.assertEqual(mapped.legacy_user_id, "legacy-user-42")

    def test_rejects_unverified_context_before_query(self):
        with self.assertRaises(NeuroSocialIdentityResolutionError):
            resolve_neurosocial_context(self.connection, {"legacy_user_id":"legacy-user-42"})
        self.connection.execute.assert_not_called()

    def test_missing_link_fails_closed(self):
        self.connection.execute.return_value.fetchone.return_value = None
        with self.assertRaises(NeuroSocialIdentityResolutionError):
            resolve_neurosocial_context(self.connection, trusted_context())

    def test_invalid_connection_and_malformed_id_rejected(self):
        with self.assertRaises(NeuroSocialIdentityResolutionError):
            resolve_neurosocial_context(object(), trusted_context())
        for row in (None, (None,), (" ",), (123,)):
            self.connection.execute.return_value.fetchone.return_value = row
            with self.subTest(row=row), self.assertRaises(NeuroSocialIdentityResolutionError):
                resolve_neurosocial_context(self.connection, trusted_context())

if __name__ == "__main__":
    unittest.main()
