"""Resolve verified legacy identities through explicit PostgreSQL account links.

This is a read-only staging seam. It never creates links, converts identifiers,
or trusts a client-supplied identity. A trusted app session context and an
active mapping plus active PostgreSQL account are both required.
"""

from modules.authenticated_context import (\n    is_verified_authenticated_context,\n    _issue_postgres_authenticated_context,\n)


class NeuroSocialIdentityResolutionError(ValueError):
    """Raised when a verified legacy account has no usable PostgreSQL link."""


def resolve_neurosocial_account_id(connection, context):
    """Resolve the current legacy account to its explicitly linked PG account."""
    if not is_verified_authenticated_context(context):
        raise NeuroSocialIdentityResolutionError(
            "A verified NeuroLens account is required."
        )
    if connection is None or not callable(getattr(connection, "execute", None)):
        raise NeuroSocialIdentityResolutionError(
            "The isolated NeuroSocial database is unavailable."
        )

    row = connection.execute(
        """
        SELECT link.user_id
        FROM neurosocial_identity_links AS link
        JOIN users AS account ON account.id = link.user_id
        WHERE link.identity_provider = %s
          AND link.external_subject = %s
          AND link.status = 'active'
          AND account.active IS TRUE
        """,
        ("legacy_app", context.legacy_user_id),
    ).fetchone()
    if row is None or type(row[0]) is not str or not row[0].strip():
        raise NeuroSocialIdentityResolutionError(
            "This account is not linked to an active NeuroSocial account."
        )
    return row[0]


def resolve_neurosocial_context(connection, legacy_context):
    """Return a server-issued PostgreSQL context for an active explicit link."""
    account_id = resolve_neurosocial_account_id(connection, legacy_context)
    try:
        return _issue_postgres_authenticated_context(legacy_context, account_id)
    except Exception as exc:
        raise NeuroSocialIdentityResolutionError(
            "The linked NeuroSocial account could not be verified."
        ) from exc
