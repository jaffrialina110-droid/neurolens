"""Compatibility wrapper tests for the canonical staging PostgreSQL boundary."""
import unittest
from unittest.mock import Mock

from modules.staging_database_config import StagingDatabaseConfigError
from modules.staging_postgres_connection import staging_postgres_connection


VALID_ENV = {
    "NEUROLENS_ENV": "staging",
    "NEUROLENS_STAGING_DATABASE_URL": (
        "postgresql://stage_user:stage_secret@staging-db.example.net/neurolens_stage"
    ),
}


class StagingPostgresConnectionTests(unittest.TestCase):
    def test_missing_staging_config_fails_before_connector(self):
        connector = Mock()
        with self.assertRaises(StagingDatabaseConfigError):
            with staging_postgres_connection(
                {"NEUROLENS_ENV": "production"}, connector=connector
            ):
                pass
        connector.assert_not_called()

    def test_success_requires_tls_rolls_back_unfinished_work_and_closes(self):
        connection = Mock()
        connector = Mock(return_value=connection)
        with staging_postgres_connection(VALID_ENV, connector=connector) as actual:
            self.assertIs(actual, connection)
        connector.assert_called_once_with(
            VALID_ENV["NEUROLENS_STAGING_DATABASE_URL"],
            connect_timeout=5,
            sslmode="require",
            application_name="neurolens-staging",
            autocommit=False,
        )
        connection.commit.assert_not_called()
        connection.rollback.assert_called_once_with()
        connection.close.assert_called_once_with()

    def test_caller_can_explicitly_commit(self):
        connection = Mock()
        connector = Mock(return_value=connection)
        with staging_postgres_connection(VALID_ENV, connector=connector) as actual:
            actual.commit()
        connection.commit.assert_called_once_with()
        connection.rollback.assert_called_once_with()
        connection.close.assert_called_once_with()

    def test_operation_error_rolls_back_and_closes(self):
        connection = Mock()
        connector = Mock(return_value=connection)
        with self.assertRaisesRegex(ValueError, "synthetic failure"):
            with staging_postgres_connection(VALID_ENV, connector=connector):
                raise ValueError("synthetic failure")
        connection.rollback.assert_called_once_with()
        connection.commit.assert_not_called()
        connection.close.assert_called_once_with()

    def test_connection_failure_does_not_attempt_cleanup_on_missing_handle(self):
        connector = Mock(side_effect=OSError("unavailable"))
        with self.assertRaisesRegex(Exception, "could not be opened"):
            with staging_postgres_connection(VALID_ENV, connector=connector):
                pass


if __name__ == "__main__":
    unittest.main()
