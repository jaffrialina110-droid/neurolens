"""Tests for verified legacy-to-NeuroSocial account resolution."""

import unittest
from unittest.mock import Mock

from modules.authenticated_context import from_server_current_user
from modules.postgres_neurosocial_identity import (
    NeuroSocialIdentityResolutionError,
    resolve_neurosocial_account_id,\n    resolve_neurosocial_context,
)


def trusted_context():
    return from_server_current_user(lambda: {
        "id": "legacy-user-42",
        "username": "legacy_member",
        "email": "legacy@example.test",
        "display_name": "Legacy Member",
        "role": "user",
    })


class NeuroSocialIdentityResolutionTests(unittest.TestCase):
    def setUp(self):
        self.connection = Mock()

    def test_resolves_only_an_active_explicit_legacy_link(self):
        self.connection.execute.return_value.fetchone.return_value = ("pg-account-a",)
        self.assertEqual(
            resolve_neurosocial_account_id(self.connection, trusted_context()),
            "pg-account-a",
        )
        sql, params = self.connection.execute.call_args.args
        self.assertIn("link.identity_provider = %s", sql)
        self.assertIn("link.external_subject = %s", sql)
        self.assertIn("link.status = 'active'", sql)
        self.assertIn("account.active IS TRUE", sql)
        self.assertEqual(params, ("legacy_app", "legacy-user-42"))

    def test_resolves_a_server_issued_postgres_context(self):
        self.connection.execute.return_value.fetchone.return_value = ("pg-account-a",)
        context = resolve_neurosocial_context(self.connection, trusted_context())
        from modules.authenticated_context import is_verified_postgres_context
        self.assertTrue(is_verified_postgres_context(context))
        self.assertEqual(context.postgres_user_id, "pg-account-a")
        self.assertEqual(context.legacy_user_id, "legacy-user-42")

    def test_rejects_unverified_identity_before_database_query(self):
        with self.assertRaises(NeuroSocialIdentityResolutionError):
            resolve_neurosocial_account_id(
                self.connection, {"legacy_user_id": "legacy-user-42"}
            )
        self.connection.execute.assert_not_called()

    def test_missing_or_revoked_link_fails_closed(self):
        self.connection.execute.return_value.fetchone.return_value = None
        with self.assertRaises(NeuroSocialIdentityResolutionError):
            resolve_neurosocial_account_id(self.connection, trusted_context())

    def test_rejects_invalid_database_connection(self):
        with self.assertRaises(NeuroSocialIdentityResolutionError):
            resolve_neurosocial_account_id(object(), trusted_context())

    def test_rejects_malformed_resolved_account_id(self):
        for row in (None, (None,), (" ",), (123,)):
            with self.subTest(row=row):
                self.connection.execute.return_value.fetchone.return_value = row
                with self.assertRaises(NeuroSocialIdentityResolutionError):
                    resolve_neurosocial_account_id(self.connection, trusted_context())


if __name__ == "__main__":
    unittest.main()
