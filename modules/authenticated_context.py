"""Narrow bridge from the server-side legacy session accessor to Phase 1.

This module does not authenticate users, read client input, or map legacy IDs
to Phase 1 integer IDs. Callers must pass the existing app's trusted
`current_user` function after its normal login/session flow.
"""

from dataclasses import dataclass, field

from modules.account_adapter import (
    AccountContextError,
    from_legacy_session_user,
)


@dataclass(frozen=True)
class AuthenticatedLegacyContext:
    """Immutable legacy identity snapshot; not a Phase 1 storage identity."""

    legacy_user_id: str
    username: str
    email: str
    display_name: str
    role: str
    identity_source: str = "legacy_app"
    _verification_token: object = field(default=None, init=False, repr=False, compare=False)


_VERIFICATION_TOKEN = object()


def is_verified_authenticated_context(context):
    """Return true only for an exact context issued by the server accessor."""
    return (
        type(context) is AuthenticatedLegacyContext
        and context._verification_token is _VERIFICATION_TOKEN
    )


def from_server_current_user(current_user_fn):
    """Build context by invoking the trusted server-side current_user accessor.

    Do not pass a user dictionary, request parameter, form value, URL value, or
    browser-provided identity. The function itself must be the existing
    app.py current_user accessor, called only after the existing login flow.
    This wrapper is not an authentication or authorization mechanism.
    """
    if not callable(current_user_fn):
        raise AccountContextError(
            "A trusted server-side current_user function is required."
        )

    try:
        user = current_user_fn()
    except Exception as exc:
        raise AccountContextError(
            "Trusted authenticated account state could not be verified."
        ) from exc
    values = from_legacy_session_user(user)
    context = AuthenticatedLegacyContext(**values)
    object.__setattr__(context, "_verification_token", _VERIFICATION_TOKEN)
    return context


@dataclass(frozen=True)
class PostgresAuthenticatedContext:
    """Server-issued PostgreSQL identity; never construct from client input."""

    postgres_user_id: str
    legacy_user_id: str
    identity_source: str = "postgres_identity_link"
    _verification_token: object = field(default=None, init=False, repr=False, compare=False)


_POSTGRES_VERIFICATION_TOKEN = object()


def _issue_postgres_authenticated_context(legacy_context, postgres_user_id):
    """Issue a mapped context only after the identity-link resolver succeeds."""
    if not is_verified_authenticated_context(legacy_context):
        raise AccountContextError("A verified legacy account is required.")
    if type(postgres_user_id) is not str or not postgres_user_id.strip() or postgres_user_id != postgres_user_id.strip():
        raise AccountContextError("A valid mapped account is required.")
    context = PostgresAuthenticatedContext(
        postgres_user_id=postgres_user_id,
        legacy_user_id=legacy_context.legacy_user_id,
    )
    object.__setattr__(context, "_verification_token", _POSTGRES_VERIFICATION_TOKEN)
    return context


def is_verified_postgres_context(context):
    """Accept only a mapped context issued by the server-side resolver."""
    return (
        type(context) is PostgresAuthenticatedContext
        and context._verification_token is _POSTGRES_VERIFICATION_TOKEN
        and context.identity_source == "postgres_identity_link"
        and type(context.postgres_user_id) is str
        and bool(context.postgres_user_id.strip())
    )
