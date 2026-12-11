"""Tests for the restricted NeuroSocial identity administration workflow."""

import unittest
from contextlib import contextmanager
from unittest.mock import Mock

from modules.postgres_neurosocial_identity_admin import (
    NeuroSocialIdentityAdministrationError,
    provision_neurosocial_identity_link,
    revoke_neurosocial_identity_link,
)


class NeuroSocialIdentityAdministrationTests(unittest.TestCase):
    def setUp(self):
        self.connection = Mock()
        self.connection.transaction = Mock(return_value=self._transaction())
        self.connection.execute.return_value.fetchone.side_effect = [
            ("approved_admin_role",), (1,), ("pg-user-7",)
        ]

    @contextmanager
    def _transaction(self):
        yield

    def test_provision_requires_allowlisted_database_session_role(self):
        self.connection.execute.return_value.fetchone.side_effect = [
            ("ordinary_app_role",), None
        ]
        with self.assertRaises(NeuroSocialIdentityAdministrationError):
            provision_neurosocial_identity_link(
                self.connection, "legacy-7", "pg-user-7", "CASE-123", "ownership-and-consent-review"
            )
        self.assertEqual(self.connection.execute.call_count, 2)

    def test_inactive_allowlisted_role_is_rejected(self):
        self.connection.execute.return_value.fetchone.side_effect = [
            ("approved_admin_role",), None
        ]
        with self.assertRaises(NeuroSocialIdentityAdministrationError):
            provision_neurosocial_identity_link(
                self.connection, "legacy-7", "pg-user-7", "CASE-123", "ownership-review"
            )
        self.assertEqual(self.connection.execute.call_count, 2)
        self.connection.transaction.assert_called_once()

    def test_provision_rejects_inactive_or_missing_target_account(self):
        self.connection.execute.return_value.fetchone.side_effect = [
            ("approved_admin_role",), (1,), None
        ]
        with self.assertRaises(NeuroSocialIdentityAdministrationError):
            provision_neurosocial_identity_link(
                self.connection, "legacy-7", "pg-user-7", "CASE-123", "ownership-review"
            )
        self.assertEqual(self.connection.execute.call_count, 3)
        self.connection.transaction.assert_called_once()
        self.assertNotIn(
            "INSERT INTO neurosocial_identity_links",
            self.connection.execute.call_args_list[-1].args[0],
        )

    def test_provision_rejects_invalid_or_missing_evidence_reference(self):
        with self.assertRaises(NeuroSocialIdentityAdministrationError):
            provision_neurosocial_identity_link(
                self.connection, "legacy-7", "pg-user-7", " ", "ownership-and-consent-review"
            )
        self.connection.execute.assert_not_called()

    def test_provision_checks_active_target_and_writes_audit(self):
        result = provision_neurosocial_identity_link(
            self.connection, "legacy-7", "pg-user-7", "CASE-123", "ownership-and-consent-review"
        )
        self.assertEqual(result["status"], "linked")
        self.assertEqual(self.connection.execute.call_count, 5)
        audit_sql = self.connection.execute.call_args_list[-1].args[0]
        self.assertIn("INSERT INTO neurosocial_identity_link_audit", audit_sql)

    def test_revoke_requires_active_link_and_writes_audit(self):
        self.connection.execute.side_effect = [
            Mock(fetchone=Mock(return_value=("approved_admin_role",))),
            Mock(fetchone=Mock(return_value=(1,))),
            Mock(fetchone=Mock(return_value=("pg-user-7",))),
            Mock(),
        ]
        result = revoke_neurosocial_identity_link(
            self.connection, "legacy-7", "CASE-124", "account-ownership-revocation-review"
        )
        self.assertEqual(result["status"], "revoked")
        self.assertIn("INSERT INTO neurosocial_identity_link_audit", self.connection.execute.call_args_list[-1].args[0])

    def test_revoke_rejects_unallowlisted_database_session_role(self):
        self.connection.execute.return_value.fetchone.side_effect = [
            ("ordinary_app_role",), None
        ]
        with self.assertRaises(NeuroSocialIdentityAdministrationError):
            revoke_neurosocial_identity_link(
                self.connection, "legacy-7", "CASE-124", "revocation-review"
            )
        self.assertEqual(self.connection.execute.call_count, 2)
        self.connection.transaction.assert_called_once()

    def test_connection_without_transaction_support_is_rejected(self):
        invalid_connection = Mock()
        invalid_connection.transaction = None
        with self.assertRaises(NeuroSocialIdentityAdministrationError):
            provision_neurosocial_identity_link(
                invalid_connection, "legacy-7", "pg-user-7", "CASE-123", "ownership-review"
            )
        invalid_connection.execute.assert_not_called()

    def test_revoke_fails_when_no_active_link_exists(self):
        self.connection.execute.return_value.fetchone.side_effect = [
            ("approved_admin_role",), (1,), None
        ]
        with self.assertRaises(NeuroSocialIdentityAdministrationError):
            revoke_neurosocial_identity_link(
                self.connection, "legacy-7", "CASE-124", "review"
            )

    def test_invalid_database_connection_is_rejected_for_revocation(self):
        with self.assertRaises(NeuroSocialIdentityAdministrationError):
            revoke_neurosocial_identity_link(
                None, "legacy-7", "CASE-124", "revocation-review"
            )

    def test_invalid_database_connection_is_rejected(self):
        with self.assertRaises(NeuroSocialIdentityAdministrationError):
            provision_neurosocial_identity_link(
                None, "legacy-7", "pg-user-7", "CASE-123", "review"
            )


if __name__ == "__main__":
    unittest.main()
