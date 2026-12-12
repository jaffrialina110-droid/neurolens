"""Tests for the restricted NeuroSocial report moderation service."""

import unittest
from unittest.mock import Mock

from modules.postgres_neurosocial_report_moderation import (
    NeuroSocialReportModerationError,
    list_pending_reports,
    review_report,
)


class NeuroSocialReportModerationTests(unittest.TestCase):
    def setUp(self):
        self.connection = Mock()
        self.connection.autocommit = False
        self.connection.execute.return_value.fetchone.side_effect = [
            ("approved_moderator",), (1,), ("reporter-a", "reported-b", "pending")
        ]

    def test_queue_requires_allowlisted_database_login_role(self):
        self.connection.execute.return_value.fetchone.side_effect = [
            ("ordinary_app_role",), None
        ]
        with self.assertRaises(NeuroSocialReportModerationError):
            list_pending_reports(self.connection)
        self.assertEqual(self.connection.execute.call_count, 2)
        self.assertIn("SELECT session_user", self.connection.execute.call_args_list[0].args[0])
        self.assertIn("neurosocial_report_moderators", self.connection.execute.call_args_list[1].args[0])

    def test_queue_is_bounded_and_returns_only_pending_reports(self):
        self.connection.execute.side_effect = [
            Mock(fetchone=Mock(return_value=("approved_moderator",))),
            Mock(fetchone=Mock(return_value=(1,))),
            Mock(fetchall=Mock(return_value=[
                ("r-1", "a", "b", "spam", "details", "pending", "timestamp")
            ])),
        ]
        reports = list_pending_reports(self.connection, 20)
        self.assertEqual(reports[0]["id"], "r-1")
        self.assertEqual(reports[0]["status"], "pending")
        self.assertIn("status = 'pending'", self.connection.execute.call_args_list[-1].args[0])
        self.assertEqual(self.connection.execute.call_args_list[-1].args[1], (20,))

    def test_queue_rejects_invalid_limit_before_database_access(self):
        for limit in (0, 101, True, "10"):
            with self.subTest(limit=limit):
                self.connection.reset_mock()
                self.connection.autocommit = False
                with self.assertRaises(NeuroSocialReportModerationError):
                    list_pending_reports(self.connection, limit)
                self.connection.execute.assert_not_called()

    def test_review_requires_allowlisted_role_and_appends_audit(self):
        result = review_report(self.connection, "r-1", "actioned", "Policy review completed.")
        self.assertEqual(result, {"report_id": "r-1", "status": "actioned"})
        calls = self.connection.execute.call_args_list
        self.assertIn("UPDATE friend_reports", calls[-2].args[0])
        self.assertIn("INSERT INTO neurosocial_report_moderation_audit", calls[-1].args[0])
        self.assertEqual(calls[-1].args[1], (
            "r-1", "reporter-a", "reported-b", "pending",
            "actioned", "approved_moderator", "Policy review completed."
        ))
        self.connection.commit.assert_not_called()
        self.connection.rollback.assert_not_called()

    def test_review_rejects_unallowlisted_role_before_report_lookup(self):
        self.connection.execute.return_value.fetchone.side_effect = [
            ("ordinary_app_role",), None
        ]
        with self.assertRaises(NeuroSocialReportModerationError):
            review_report(self.connection, "r-1", "dismissed", "Reviewed.")
        self.assertEqual(self.connection.execute.call_count, 2)

    def test_review_rejects_invalid_values_before_database_access(self):
        invalid = [
            ("", "dismissed", "Reviewed."),
            ("r-1", "pending", "Reviewed."),
            ("r-1", "dismissed", " "),
            ("r-1", "dismissed", "x" * 501),
        ]
        for args in invalid:
            with self.subTest(args=args):
                self.connection.reset_mock()
                self.connection.autocommit = False
                with self.assertRaises(NeuroSocialReportModerationError):
                    review_report(self.connection, *args)
                self.connection.execute.assert_not_called()

    def test_review_rejects_missing_or_already_reviewed_report(self):
        self.connection.execute.return_value.fetchone.side_effect = [
            ("approved_moderator",), (1,), None
        ]
        with self.assertRaises(NeuroSocialReportModerationError):
            review_report(self.connection, "r-1", "dismissed", "Duplicate report.")
        self.assertEqual(self.connection.execute.call_count, 3)

    def test_autocommit_connection_is_rejected(self):
        self.connection.autocommit = True
        with self.assertRaises(NeuroSocialReportModerationError):
            list_pending_reports(self.connection)
        self.connection.execute.assert_not_called()


if __name__ == "__main__":
    unittest.main()
