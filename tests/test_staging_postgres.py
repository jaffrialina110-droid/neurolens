"""Tests for the isolated PostgreSQL staging connection boundary."""

import unittest

from modules.staging_postgres import (
    StagingDatabaseConnectionError,
    staging_database_connection,
)


class FakeConnection:
    def __init__(self):
        self.rollback_calls = 0
        self.close_calls = 0

    def rollback(self):
        self.rollback_calls += 1

    def close(self):
        self.close_calls += 1


class StagingPostgresConnectionTests(unittest.TestCase):
    def setUp(self):
        self.environ = {
            "NEUROLENS_ENV": "staging",
            "NEUROLENS_STAGING_DATABASE_URL": (
                "postgresql://stage_user:secret@staging-db.example.net/neurolens_stage"
            ),
        }

    def test_uses_tls_bounded_timeout_and_staging_application_name(self):
        connection = FakeConnection()
        calls = []

        def connector(url, **kwargs):
            calls.append((url, kwargs))
            return connection

        with staging_database_connection(self.environ, connector):
            pass

        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][0], self.environ["NEUROLENS_STAGING_DATABASE_URL"])
        self.assertEqual(calls[0][1], {
            "connect_timeout": 5,
            "sslmode": "require",
            "application_name": "neurolens-staging",
            "autocommit": False,
        })
        self.assertEqual(connection.rollback_calls, 1)
        self.assertEqual(connection.close_calls, 1)

    def test_missing_staging_config_never_calls_connector(self):
        calls = []

        def connector(*args, **kwargs):
            calls.append((args, kwargs))
            return FakeConnection()

        with self.assertRaises(ValueError):
            with staging_database_connection({}, connector):
                self.fail("Connection must not be opened.")

        self.assertEqual(calls, [])

    def test_rolls_back_and_closes_after_caller_exception(self):
        connection = FakeConnection()

        def connector(*args, **kwargs):
            return connection

        with self.assertRaisesRegex(RuntimeError, "synthetic failure"):
            with staging_database_connection(self.environ, connector):
                raise RuntimeError("synthetic failure")

        self.assertEqual(connection.rollback_calls, 1)
        self.assertEqual(connection.close_calls, 1)

    def test_connection_error_is_sanitized(self):
        def connector(*args, **kwargs):
            raise RuntimeError("password=do-not-leak")

        with self.assertRaises(StagingDatabaseConnectionError) as caught:
            with staging_database_connection(self.environ, connector):
                pass

        self.assertNotIn("do-not-leak", str(caught.exception))

    def test_does_not_auto_commit(self):
        connection = FakeConnection()

        def connector(*args, **kwargs):
            return connection

        with staging_database_connection(self.environ, connector):
            self.assertFalse(hasattr(connection, "commit"))

        self.assertEqual(connection.rollback_calls, 1)


if __name__ == "__main__":
    unittest.main()
