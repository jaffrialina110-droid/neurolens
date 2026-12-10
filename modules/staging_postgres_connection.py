"""Isolated PostgreSQL connection lifecycle for NeuroSocial staging.

This factory is intentionally not wired into app.py or the active navigation.
It opens a connection only from the explicit staging-only configuration and
never falls back to either SQLite database or production Supabase settings.
"""

from contextlib import contextmanager

from modules.staging_database_config import load_staging_database_config


@contextmanager
def staging_postgres_connection(environ=None, connector=None):
    """Yield one staging PostgreSQL connection with explicit transaction cleanup.

    connector exists for isolated tests. Production callers must omit it so
    the optional psycopg driver is loaded internally. The database URL remains
    server-side and is never returned or logged by this module.
    """
    config = load_staging_database_config(environ)

    if connector is None:
        try:
            import psycopg
        except ImportError as exc:
            raise RuntimeError(
                "The optional psycopg driver is required for staging PostgreSQL."
            ) from exc
        connector = psycopg.connect

    connection = None
    try:
        connection = connector(
            config.url,
            connect_timeout=5,
            autocommit=False,
        )
        yield connection
        connection.commit()
    except Exception:
        if connection is not None:
            try:
                connection.rollback()
            except Exception:
                # Preserve the original operation/commit exception.
                pass
        raise
    finally:
        if connection is not None:
            try:
                connection.close()
            except Exception:
                # Connection cleanup must not mask the operation result.
                pass
