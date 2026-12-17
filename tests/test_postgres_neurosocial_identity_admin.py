"""Tests for the restricted NeuroSocial identity administration workflow."""

import unittest
from unittest.mock import Mock

from modules.postgres_neurosocial_identity_admin import (
    NeuroSocialIdentityAdministrationError,
    provision_neurosocial_identity_link,
    revoke_neurosocial_identity_link,
)


class NeuroSocialIdentityAdministrationTests(unittest.TestCase):
    def setUp(self):
        self.connection = Mock()
        self.connection.autocommit = False
        self.connection.execute.return_value.fetchone.side_effect = [
            ("approved_admin_role",), (1,), ("pg-user-7",)
        ]

    def test_provision_requires_allowlisted_database_session_role(self):
        self.connection.execute.return_value.fetchone.side_effect = [
            ("ordinary_app_role",), None
        ]
        with self.assertRaises(NeuroSocialIdentityAdministrationError):
            provision_neurosocial_identity_link(
                self.connection, "legacy-7", "pg-user-7", "CASE-123", "ownership-and-consent-review"
            )
        self.assertEqual(self.connection.execute.call_count, 2)
        executed_sql = [call.args[0] for call in self.connection.execute.call_args_list]
        self.assertIn("SELECT session_user", executed_sql[0])
        self.assertIn("FROM neurosocial_identity_link_admins", executed_sql[1])
        self.assertFalse(any("FROM users" in sql for sql in executed_sql))
        self.assertFalse(any("INSERT INTO neurosocial_identity_links" in sql for sql in executed_sql))
        self.assertFalse(any("INSERT INTO neurosocial_identity_link_audit" in sql for sql in executed_sql))

    def test_inactive_allowlisted_role_is_rejected(self):
        self.connection.execute.return_value.fetchone.side_effect = [
            ("approved_admin_role",), None
        ]
        with self.assertRaises(NeuroSocialIdentityAdministrationError):
            provision_neurosocial_identity_link(
                self.connection, "legacy-7", "pg-user-7", "CASE-123", "ownership-review"
            )
        self.assertEqual(self.connection.execute.call_count, 2)

    def test_provision_rejects_inactive_or_missing_target_account(self):
        self.connection.execute.return_value.fetchone.side_effect = [
            ("approved_admin_role",), (1,), None
        ]
        with self.assertRaises(NeuroSocialIdentityAdministrationError):
            provision_neurosocial_identity_link(
                self.connection, "legacy-7", "pg-user-7", "CASE-123", "ownership-review"
            )
        self.assertEqual(self.connection.execute.call_count, 3)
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
        self.assertIn(
            "INSERT INTO neurosocial_identity_link_audit",
            self.connection.execute.call_args_list[-1].args[0],
        )
        self.connection.commit.assert_not_called()
        self.connection.rollback.assert_not_called()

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
        self.assertIn(
            "INSERT INTO neurosocial_identity_link_audit",
            self.connection.execute.call_args_list[-1].args[0],
        )
        self.connection.commit.assert_not_called()
        self.connection.rollback.assert_not_called()

    def test_revoke_rejects_unallowlisted_database_session_role(self):
        self.connection.execute.return_value.fetchone.side_effect = [
            ("ordinary_app_role",), None
        ]
        with self.assertRaises(NeuroSocialIdentityAdministrationError):
            revoke_neurosocial_identity_link(
                self.connection, "legacy-7", "CASE-124", "revocation-review"
            )
        self.assertEqual(self.connection.execute.call_count, 2)
        executed_sql = [call.args[0] for call in self.connection.execute.call_args_list]
        self.assertIn("SELECT session_user", executed_sql[0])
        self.assertIn("FROM neurosocial_identity_link_admins", executed_sql[1])
        self.assertFalse(any("UPDATE neurosocial_identity_links" in sql for sql in executed_sql))
        self.assertFalse(any("INSERT INTO neurosocial_identity_link_audit" in sql for sql in executed_sql))

    def test_autocommit_connection_is_rejected_to_preserve_atomicity(self):
        self.connection.autocommit = True
        with self.assertRaises(NeuroSocialIdentityAdministrationError):
            provision_neurosocial_identity_link(
                self.connection, "legacy-7", "pg-user-7", "CASE-123", "ownership-review"
            )
        self.connection.execute.assert_not_called()

    def test_connection_without_autocommit_disabled_is_rejected(self):
        self.connection.autocommit = None
        with self.assertRaises(NeuroSocialIdentityAdministrationError):
            provision_neurosocial_identity_link(
                self.connection, "legacy-7", "pg-user-7", "CASE-123", "ownership-review"
            )
        self.connection.execute.assert_not_called()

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
