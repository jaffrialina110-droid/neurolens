"""Fail-closed configuration contract for a future isolated staging database.

This module validates configuration only. It does not open a connection,
select a provider, create schema, or make the active app use this database.
"""

from dataclasses import dataclass, field
import os
from urllib.parse import urlsplit


class StagingDatabaseConfigError(ValueError):
    """Raised when isolated staging database configuration is unsafe or absent."""


@dataclass(frozen=True)
class StagingDatabaseConfig:
    """Validated staging-only connection URL; repr never reveals credentials."""

    url: str = field(repr=False)

    def __repr__(self):
        return "StagingDatabaseConfig(url='<redacted>')"


def load_staging_database_config(environ=None):
    """Load only explicit staging settings; never fall back to other stores.

    Required:
      NEUROLENS_ENV=staging
      NEUROLENS_STAGING_DATABASE_URL=postgresql://...

    The URL is a secret and must remain server-side. This function deliberately
    does not read NEUROLENS_DB, NEUROLENS_DB_PATH, SUPABASE_KEY, or
    SUPABASE_ANON_KEY.
    """
    values = os.environ if environ is None else environ
    if values.get("NEUROLENS_ENV", "").strip().lower() != "staging":
        raise StagingDatabaseConfigError("The staging environment marker is required.")

    url = values.get("NEUROLENS_STAGING_DATABASE_URL", "")
    if type(url) is not str or not url.strip():
        raise StagingDatabaseConfigError("An explicit staging database URL is required.")
    url = url.strip()

    try:
        parsed = urlsplit(url)
        hostname = (parsed.hostname or "").lower()
        database = parsed.path.lstrip("/").lower()
        port = parsed.port
    except ValueError as exc:
        raise StagingDatabaseConfigError("The staging database URL is invalid.") from exc

    if parsed.scheme not in {"postgres", "postgresql"} or not hostname or not database:
        raise StagingDatabaseConfigError(
            "Only an explicit PostgreSQL staging database URL is accepted."
        )
    if parsed.fragment:
        raise StagingDatabaseConfigError("Database URL fragments are not allowed.")

    # Defense in depth: reject obvious production identifiers. Provider-specific
    # project IDs still require owner review; this is not proof of isolation.
    identifiers = (hostname, database)
    if any(
        token in {"prod", "production", "live"}
        for value in identifiers
        for token in value.replace("_", "-").replace(".", "-").split("-")
    ):
        raise StagingDatabaseConfigError(
            "Production-like database identifiers are not allowed in staging."
        )

    return StagingDatabaseConfig(url=url)
