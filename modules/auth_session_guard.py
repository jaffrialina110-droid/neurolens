"""Fail-closed adapter for revalidating a legacy authenticated session.

All callbacks must read trusted server-side state. This module does not create
sessions, authenticate credentials, or provide authorization by itself.
"""

from dataclasses import dataclass
import secrets


def new_auth_session_id():
    """Create an unpredictable server-side reference for one login session.

    Store the returned value only in trusted server-side session state. Rotate
    it after every successful login and invalidate it on logout. It is not a
    credential and must never be accepted from client input.
    """
    value = secrets.token_urlsafe(32)
    if (
        type(value) is not str
        or not value
        or len(value) > 256
        or not value.isprintable()
        or any(character.isspace() for character in value)
    ):
        raise AuthSessionError("Could not create a valid authentication session reference.")
    return value


class AuthSessionError(ValueError):
    """Raised when trusted authentication-session state is unavailable."""


@dataclass(frozen=True)
class ActiveAuthSession:
    legacy_user_id: str
    auth_session_id: str
    session_generation: int


def resolve_active_auth_session(
    *,
    current_user_fn,
    auth_session_id_fn,
    account_is_active_fn,
    session_generation_fn,
):
    """Revalidate identity, active status, and session generation on each call.

    The callbacks must be trusted server-side functions. The session ID must
    be unguessable, server-generated, rotated on login, and revoked on logout.
    The generation must be server-controlled and incremented when sessions
    should be invalidated (for example password reset or global logout).
    """
    callbacks = (
        current_user_fn,
        auth_session_id_fn,
        account_is_active_fn,
        session_generation_fn,
    )
    if not all(callable(callback) for callback in callbacks):
        raise AuthSessionError("All trusted server-side callbacks are required.")

    try:
        user = current_user_fn()
    except Exception as exc:
        raise AuthSessionError("Trusted authentication state could not be verified.") from exc
    if type(user) is not dict:
        raise AuthSessionError("No authenticated server-side user is available.")

    legacy_user_id = user.get("id")
    if (
        type(legacy_user_id) is not str
        or not legacy_user_id
        or legacy_user_id != legacy_user_id.strip()
        or len(legacy_user_id) > 128
    ):
        raise AuthSessionError("A valid authenticated user ID is required.")

    try:
        session_id = auth_session_id_fn()
    except Exception as exc:
        raise AuthSessionError("Trusted authentication state could not be verified.") from exc
    if (
        type(session_id) is not str
        or not session_id
        or len(session_id) > 256
        or not session_id.isprintable()
        or any(character.isspace() for character in session_id)
    ):
        raise AuthSessionError("A server-controlled authentication session ID is required.")

    try:
        active = account_is_active_fn(legacy_user_id)
    except Exception as exc:
        raise AuthSessionError("Trusted authentication state could not be verified.") from exc
    if active is not True:
        raise AuthSessionError("The account is inactive or could not be verified.")

    try:
        generation = session_generation_fn(legacy_user_id)
    except Exception as exc:
        raise AuthSessionError("Trusted authentication state could not be verified.") from exc
    if type(generation) is not int or generation < 0:
        raise AuthSessionError("A valid server-controlled session generation is required.")

    return ActiveAuthSession(
        legacy_user_id=legacy_user_id,
        auth_session_id=session_id,
        session_generation=generation,
    )


def session_generation_matches(authenticated_generation, current_generation):
    """Return true only when the login-time generation still matches server state.

    authenticated_generation must be the generation captured in trusted
    server-side session state at login. current_generation must be freshly
    read from the authoritative account store. A mismatch invalidates the
    authentication session and any private unlock bound to it.
    """
    for value in (authenticated_generation, current_generation):
        if type(value) is not int or value < 0:
            return False
    return authenticated_generation == current_generation


def active_session_generation_matches(
    authenticated_generation,
    active_session,
    *,
    authenticated_user_id,
    authenticated_session_id,
):
    """Bind login-time identity/session and generation to freshly read state.

    All login-time values must come from trusted server-side session state.
    The active context must be the exact immutable result type returned by
    resolve_active_auth_session. Identity, session reference, and generation
    must all match; malformed or substituted contexts fail closed.
    """
    if type(active_session) is not ActiveAuthSession:
        return False
    if (
        type(active_session.legacy_user_id) is not str
        or not active_session.legacy_user_id
        or active_session.legacy_user_id != active_session.legacy_user_id.strip()
        or len(active_session.legacy_user_id) > 128
    ):
        return False
    if (
        type(active_session.auth_session_id) is not str
        or not active_session.auth_session_id
        or len(active_session.auth_session_id) > 256
        or not active_session.auth_session_id.isprintable()
        or any(character.isspace() for character in active_session.auth_session_id)
    ):
        return False
    if type(active_session.session_generation) is not int or active_session.session_generation < 0:
        return False
    if type(authenticated_generation) is not int or authenticated_generation < 0:
        return False
    if (
        type(authenticated_user_id) is not str
        or not authenticated_user_id
        or authenticated_user_id != authenticated_user_id.strip()
        or len(authenticated_user_id) > 128
    ):
        return False
    if (
        type(authenticated_session_id) is not str
        or not authenticated_session_id
        or len(authenticated_session_id) > 256
        or not authenticated_session_id.isprintable()
        or any(character.isspace() for character in authenticated_session_id)
    ):
        return False
    return (
        active_session.legacy_user_id == authenticated_user_id
        and active_session.auth_session_id == authenticated_session_id
        and session_generation_matches(
            authenticated_generation, active_session.session_generation
        )
    )
