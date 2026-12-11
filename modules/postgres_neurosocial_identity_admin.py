"""Controlled provisioning and revocation of NeuroSocial identity links.

This is an administrative database workflow, not a user-facing account-link
endpoint. The database login role must be allowlisted by a DBA in
neurosocial_identity_link_admins. Ownership/consent checks happen in the
approved human verification process and are recorded by reference and method.
The function does not infer identity from profile attributes.
"""


class NeuroSocialIdentityAdministrationError(PermissionError):
    """Raised when an identity-link admin action is not authorized or valid."""


def _required_text(value, field, limit=200):
    if type(value) is not str or not value or value != value.strip() or len(value) > limit:
        raise NeuroSocialIdentityAdministrationError(f"A valid {field} is required.")
    return value


def _validate_connection(connection):
    if connection is None or not callable(getattr(connection, "execute", None)) or not callable(
        getattr(connection, "transaction", None)
    ):
        raise NeuroSocialIdentityAdministrationError("An administrative database connection is required.")


def _authorized_actor(connection):
    if connection is None or not callable(getattr(connection, "execute", None)):
        raise NeuroSocialIdentityAdministrationError("An administrative database connection is required.")
    actor_row = connection.execute("SELECT session_user").fetchone()
    if not actor_row or type(actor_row[0]) is not str or not actor_row[0]:
        raise NeuroSocialIdentityAdministrationError("The database actor could not be verified.")
    actor = actor_row[0]
    allowed = connection.execute(
        """
        SELECT 1
        FROM neurosocial_identity_link_admins
        WHERE db_role = %s AND active IS TRUE
        """,
        (actor,),
    ).fetchone()
    if allowed is None:
        raise NeuroSocialIdentityAdministrationError("This database role is not authorized to manage identity links.")
    return actor


def provision_neurosocial_identity_link(
    connection, external_subject, postgres_user_id, approval_reference, verification_method
):
    """Create one explicit link and its audit event in the caller's transaction.

    Call only from a restricted server-side administrative workflow after
    independently verifying account ownership and consent. Never expose this
    function directly to a browser or ordinary authenticated user.
    """
    external_subject = _required_text(external_subject, "legacy account subject", 128)
    postgres_user_id = _required_text(postgres_user_id, "PostgreSQL account ID", 128)
    approval_reference = _required_text(approval_reference, "approval reference")
    verification_method = _required_text(verification_method, "verification method")

    _validate_connection(connection)
    with connection.transaction():
        actor = _authorized_actor(connection)
        account = connection.execute(
            "SELECT id FROM users WHERE id = %s AND active IS TRUE",
            (postgres_user_id,),
        ).fetchone()
        if account is None:
            raise NeuroSocialIdentityAdministrationError("The target PostgreSQL account is missing or inactive.")

        connection.execute(
            """
            INSERT INTO neurosocial_identity_links
                (identity_provider, external_subject, user_id)
            VALUES (%s, %s, %s)
            """,
            ("legacy_app", external_subject, postgres_user_id),
        )
        connection.execute(
            """
            INSERT INTO neurosocial_identity_link_audit
                (event_type, identity_provider, external_subject, user_id,
                 actor_db_role, approval_reference, verification_method)
            VALUES ('linked', 'legacy_app', %s, %s, %s, %s, %s)
            """,
            (external_subject, postgres_user_id, actor, approval_reference, verification_method),
        )
    return {"status": "linked", "external_subject": external_subject, "postgres_user_id": postgres_user_id}


def revoke_neurosocial_identity_link(
    connection, external_subject, approval_reference, verification_method
):
    """Revoke an active link and append its audit event atomically."""
    external_subject = _required_text(external_subject, "legacy account subject", 128)
    approval_reference = _required_text(approval_reference, "approval reference")
    verification_method = _required_text(verification_method, "verification method")

    _validate_connection(connection)
    with connection.transaction():
        actor = _authorized_actor(connection)
        row = connection.execute(
            """
            UPDATE neurosocial_identity_links
            SET status = 'revoked', revoked_at = CURRENT_TIMESTAMP
            WHERE identity_provider = 'legacy_app'
              AND external_subject = %s
              AND status = 'active'
            RETURNING user_id
            """,
            (external_subject,),
        ).fetchone()
        if row is None:
            raise NeuroSocialIdentityAdministrationError("No active identity link exists for this account.")
        connection.execute(
            """
            INSERT INTO neurosocial_identity_link_audit
                (event_type, identity_provider, external_subject, user_id,
                 actor_db_role, approval_reference, verification_method)
            VALUES ('revoked', 'legacy_app', %s, %s, %s, %s, %s)
            """,
            (external_subject, row[0], actor, approval_reference, verification_method),
        )
    return {"status": "revoked", "external_subject": external_subject, "postgres_user_id": row[0]}
