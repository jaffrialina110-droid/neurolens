"""Backward-compatible name for the canonical isolated staging connection.

All staging callers share one fail-closed boundary: TLS is required, callers
explicitly commit, and unfinished transactions are rolled back on exit.
"""
from contextlib import contextmanager

from modules.staging_postgres import staging_database_connection


@contextmanager
def staging_postgres_connection(environ=None, connector=None):
    """Yield a staging connection using the canonical TLS/transaction policy.

    The caller owns successful commits. This compatibility wrapper deliberately
    does not auto-commit, and never creates a weaker connection configuration.
    """
    with staging_database_connection(environ=environ, connector=connector) as connection:
        yield connection
