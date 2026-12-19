"""Shared SQLite connection configuration for NeuroLens databases."""

import sqlite3


def configure_sqlite_connection(connection: sqlite3.Connection) -> sqlite3.Connection:
    """Enable row access by column name and enforce declared foreign keys."""
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    enabled = connection.execute("PRAGMA foreign_keys").fetchone()[0]
    if enabled != 1:
        raise RuntimeError("SQLite foreign-key enforcement could not be enabled")
    return connection
