"""Explicitly gated PostgreSQL NeuroSocial staging runtime.

This entry point never falls back to the legacy SQLite social store. It requires
an explicit staging flag, staging-only PostgreSQL configuration, and the
existing server-side authenticated account accessor.
"""

from modules.postgres_neurosocial_page import render_postgres_neurosocial
from modules.postgres_neurosocial_services import PostgresNeuroSocialServices
from modules.staging_postgres import staging_database_connection


def render_staging_neurosocial(
    st,
    current_user_fn,
    authenticated,
    environ=None,
    connector=None,
):
    """Render PostgreSQL NeuroSocial only when staging is explicitly enabled."""
    values = __import__("os").environ if environ is None else environ

    if values.get("NEUROLENS_ENABLE_POSTGRES_NEUROSOCIAL", "").strip() != "1":
        st.info(
            "NeuroSocial PostgreSQL preview is not enabled. "
            "This staging-only integration remains disabled by default."
        )
        return "disabled"

    if authenticated is not True:
        st.warning("Please log in to access NeuroSocial.")
        return "unauthenticated"

    from modules.authenticated_context import from_server_current_user

    try:
        context = from_server_current_user(current_user_fn)
        with staging_database_connection(environ=values, connector=connector) as connection:
            services = PostgresNeuroSocialServices(connection)
            render_postgres_neurosocial(st, connection, services, context)
        return "rendered"
    except Exception:
        # Keep credentials, provider diagnostics, SQL, and account details private.
        st.error(
            "NeuroSocial staging is not ready. Verify the isolated staging "
            "database, migrations, and account identity link."
        )
        return "unavailable"
