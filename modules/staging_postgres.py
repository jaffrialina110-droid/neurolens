"""Fail-closed PostgreSQL connection boundary for gated NeuroSocial staging.

The app invokes this factory only through the explicitly gated
PostgreSQL NeuroSocial route. It opens only an explicitly configured staging
database, requires TLS, and never commits work on behalf of callers.
Callers own explicit transactions. It is not the primary account database.
"""

from contextlib import contextmanager
import importlib

from modules.staging_database_config import (
    StagingDatabaseConfigError,
    load_staging_database_config,
)


class StagingDatabaseConnectionError(RuntimeError):
    """Raised without exposing database credentials or provider error details."""


@contextmanager
def staging_database_connection(environ=None, connector=None):
    """Yield one staging PostgreSQL connection and always clean it up.

    connector exists for isolated tests. Production callers should omit it,
    allowing the optional psycopg driver to be loaded lazily. The caller must
    explicitly commit successful transactions; this boundary rolls back any
    uncommitted work and closes the connection on every exit path.
    """
    try:
        config = load_staging_database_config(environ)
    except StagingDatabaseConfigError:
        raise

    if connector is None:
        try:
            connector = importlib.import_module("psycopg").connect
        except (ImportError, AttributeError) as exc:
            raise StagingDatabaseConnectionError(
                "The optional PostgreSQL driver is not installed."
            ) from exc

    try:
        connection = connector(
            config.url,
            connect_timeout=5,
            sslmode="require",
            application_name="neurolens-staging",
            autocommit=False,
        )
    except Exception as exc:
        raise StagingDatabaseConnectionError(
            "The isolated staging database connection could not be opened."
        ) from exc

    try:
        yield connection
    finally:
        # Do not allow an unfinished transaction to leak into a later request.
        try:
            connection.rollback()
        except Exception:
            pass
        try:
            connection.close()
        except Exception:
            pass
