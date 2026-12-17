"""Tests for the explicitly gated PostgreSQL NeuroSocial runtime."""

import unittest
from unittest.mock import Mock, patch

from modules.postgres_neurosocial_runtime import render_staging_neurosocial


class NeuroSocialRuntimeGateTests(unittest.TestCase):
    def test_disabled_by_default_without_opening_database(self):
        st = Mock()
        connector = Mock()
        result = render_staging_neurosocial(
            st, Mock(), True, environ={}, connector=connector
        )
        self.assertEqual(result, "disabled")
        connector.assert_not_called()
        st.info.assert_called_once()

    def test_requires_authenticated_session_before_database_connection(self):
        st = Mock()
        connector = Mock()
        result = render_staging_neurosocial(
            st,
            Mock(),
            False,
            environ={
                "NEUROLENS_ENABLE_POSTGRES_NEUROSOCIAL": "1",
                "NEUROLENS_ENV": "staging",
                "NEUROLENS_STAGING_DATABASE_URL": "postgresql://user:pass@localhost/staging",
            },
            connector=connector,
        )
        self.assertEqual(result, "unauthenticated")
        connector.assert_not_called()
        st.warning.assert_called_once()

    def test_unavailable_server_account_context_does_not_open_database(self):
        st = Mock()
        connector = Mock()

        def revoked_or_missing_account():
            raise RuntimeError("account session is no longer valid")

        result = render_staging_neurosocial(
            st,
            revoked_or_missing_account,
            True,
            environ={
                "NEUROLENS_ENABLE_POSTGRES_NEUROSOCIAL": "1",
                "NEUROLENS_ENV": "staging",
                "NEUROLENS_STAGING_DATABASE_URL": "postgresql://user:pass@localhost/staging",
            },
            connector=connector,
        )

        self.assertEqual(result, "unavailable")
        connector.assert_not_called()
        st.error.assert_called_once()

    def test_enabled_runtime_uses_only_explicit_staging_connection(self):
        st = Mock()
        connection = Mock()
        connector = Mock(return_value=connection)
        current_user = Mock(return_value={
            "id": "legacy-user",
            "username": "member",
            "email": "member@example.test",
            "display_name": "Member",
            "role": "user",
        })
        environ = {
            "NEUROLENS_ENABLE_POSTGRES_NEUROSOCIAL": "1",
            "NEUROLENS_ENV": "staging",
            "NEUROLENS_STAGING_DATABASE_URL": "postgresql://user:pass@localhost/staging",
        }
        with patch(
            "modules.postgres_neurosocial_runtime.render_postgres_neurosocial"
        ) as render:
            result = render_staging_neurosocial(
                st, current_user, True, environ=environ, connector=connector
            )
        self.assertEqual(result, "rendered")
        connector.assert_called_once()
        kwargs = connector.call_args.kwargs
        self.assertEqual(kwargs["sslmode"], "require")
        render.assert_called_once()
        connection.rollback.assert_called_once()
        connection.close.assert_called_once()

    def test_never_falls_back_when_staging_configuration_is_missing(self):
        st = Mock()
        connector = Mock()
        result = render_staging_neurosocial(
            st,
            lambda: {"id": "legacy-user", "username": "member",
                     "email": "member@example.test", "display_name": "Member",
                     "role": "user"},
            True,
            environ={"NEUROLENS_ENABLE_POSTGRES_NEUROSOCIAL": "1"},
            connector=connector,
        )
        self.assertEqual(result, "unavailable")
        connector.assert_not_called()
        st.error.assert_called_once()


if __name__ == "__main__":
    unittest.main()
