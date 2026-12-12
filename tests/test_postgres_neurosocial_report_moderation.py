"""Tests for the database-enforced NeuroSocial report moderation service."""

import unittest
from unittest.mock import Mock

from modules.postgres_neurosocial_report_moderation import (
    NeuroSocialReportModerationError,
    list_pending_reports,
    review_report,
)


class DatabaseError(Exception):
    def __init__(self, sqlstate):
        super().__init__("simulated database error")
        self.sqlstate = sqlstate


class NeuroSocialReportModerationTests(unittest.TestCase):
    def setUp(self):
        self.connection = Mock()
        self.connection.autocommit = False

    def test_queue_calls_database_security_function(self):
        self.connection.execute.return_value.fetchall.return_value = [
            ("r-1", "a", "b", "spam", "details", "pending", "timestamp")
        ]
        reports = list_pending_reports(self.connection, 20)
        self.assertEqual(reports[0]["id"], "r-1")
        self.assertEqual(reports[0]["status"], "pending")
        self.connection.execute.assert_called_once_with(
            "SELECT * FROM neurosocial_list_pending_reports(%s)", (20,)
        )

    def test_queue_maps_database_permission_denial(self):
        self.connection.execute.side_effect = DatabaseError("42501")
        with self.assertRaises(NeuroSocialReportModerationError):
            list_pending_reports(self.connection)

    def test_queue_rejects_invalid_limit_before_database_access(self):
        for limit in (0, 101, True, "10", None):
            with self.subTest(limit=limit):
                self.connection.reset_mock()
                self.connection.autocommit = False
                with self.assertRaises(NeuroSocialReportModerationError):
                    list_pending_reports(self.connection, limit)
                self.connection.execute.assert_not_called()

    def test_review_calls_atomic_database_function(self):
        self.connection.execute.return_value.fetchone.return_value = ("r-1", "actioned")
        result = review_report(self.connection, "r-1", "actioned", "Policy review completed.")
        self.assertEqual(result, {"report_id": "r-1", "status": "actioned"})
        self.connection.execute.assert_called_once_with(
            "SELECT report_id, status FROM neurosocial_review_report(%s, %s, %s)",
            ("r-1", "actioned", "Policy review completed."),
        )
        self.connection.commit.assert_not_called()
        self.connection.rollback.assert_not_called()

    def test_review_maps_unallowlisted_role(self):
        self.connection.execute.side_effect = DatabaseError("42501")
        with self.assertRaises(NeuroSocialReportModerationError):
            review_report(self.connection, "r-1", "dismissed", "Reviewed.")

    def test_review_maps_missing_or_already_reviewed_report(self):
        self.connection.execute.side_effect = DatabaseError("P0002")
        with self.assertRaises(NeuroSocialReportModerationError):
            review_report(self.connection, "r-1", "dismissed", "Reviewed.")

    def test_review_rejects_invalid_values_before_database_access(self):
        invalid = [
            ("", "dismissed", "Reviewed."),
            ("r-1", "pending", "Reviewed."),
            ("r-1", [], "Reviewed."),
            ("r-1", "dismissed", " "),
            ("r-1", "dismissed", "x" * 501),
            ("r-1", "dismissed", None),
        ]
        for args in invalid:
            with self.subTest(args=args):
                self.connection.reset_mock()
                self.connection.autocommit = False
                with self.assertRaises(NeuroSocialReportModerationError):
                    review_report(self.connection, *args)
                self.connection.execute.assert_not_called()

    def test_review_rejects_missing_database_confirmation(self):
        self.connection.execute.return_value.fetchone.return_value = None
        with self.assertRaises(NeuroSocialReportModerationError):
            review_report(self.connection, "r-1", "dismissed", "Reviewed.")

    def test_autocommit_connection_is_rejected(self):
        self.connection.autocommit = True
        with self.assertRaises(NeuroSocialReportModerationError):
            list_pending_reports(self.connection)
        self.connection.execute.assert_not_called()


if __name__ == "__main__":
    unittest.main()
