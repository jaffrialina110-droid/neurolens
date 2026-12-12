"""Safety and transaction contract tests for the PostgreSQL NeuroSocial UI."""
import unittest
from unittest.mock import Mock

from modules.authenticated_context import from_server_current_user
from modules.postgres_neurosocial_page import _mutate, _safe_error, render_postgres_neurosocial
from modules.postgres_friend_repository import PostgresFriendRepositoryError
from modules.postgres_friend_game_repository import PostgresFriendGameError


def trusted_context():
    return from_server_current_user(lambda: {
        "id": "legacy-user-a",
        "username": "member_a",
        "email": "a@example.test",
        "display_name": "Member A",
        "role": "user",
    })


class PostgresNeuroSocialPageTests(unittest.TestCase):
    def test_renderer_rejects_forged_context_before_any_ui_output(self):
        st = Mock()
        with self.assertRaises(ValueError):
            render_postgres_neurosocial(st, Mock(), Mock(), {"legacy_user_id": "forged"})
        st.title.assert_not_called()

    def test_renderer_rejects_missing_connection_before_ui_output(self):
        st = Mock()
        with self.assertRaises(ValueError):
            render_postgres_neurosocial(st, None, Mock(), trusted_context())
        st.title.assert_not_called()

    def test_renderer_rejects_services_bound_to_a_different_connection(self):
        st = Mock()
        connection = Mock()
        services = Mock()
        services.is_bound_to.return_value = False
        with self.assertRaises(ValueError):
            render_postgres_neurosocial(st, connection, services, trusted_context())
        st.title.assert_not_called()

    def test_successful_mutation_commits_and_returns_result(self):
        st, connection = Mock(), Mock()
        result = _mutate(st, connection, lambda: "request-1", "Saved")
        self.assertEqual(result, "request-1")
        connection.commit.assert_called_once_with()
        connection.rollback.assert_not_called()
        st.success.assert_called_once_with("Saved")

    def test_failed_mutation_rolls_back_and_does_not_report_success(self):
        st, connection = Mock(), Mock()

        def fail():
            raise RuntimeError("database operation failed")

        result = _mutate(st, connection, fail, "Must not appear")
        self.assertIsNone(result)
        connection.rollback.assert_called_once_with()
        connection.commit.assert_not_called()
        st.success.assert_not_called()
        st.error.assert_called_once()

    def test_safe_error_hides_database_details(self):
        st = Mock()
        _safe_error(st, RuntimeError("db host staging.internal:5432 rejected SQL"))
        st.error.assert_called_once_with(
            "NeuroSocial could not complete that action. Please try again."
        )

    def test_safe_error_shows_known_friend_validation_message(self):
        st = Mock()
        _safe_error(st, PostgresFriendRepositoryError("Daily friend request limit reached."))
        st.error.assert_called_once_with("Daily friend request limit reached.")

    def test_safe_error_shows_known_game_validation_message(self):
        st = Mock()
        _safe_error(st, PostgresFriendGameError("Your answer has already been submitted."))
        st.error.assert_called_once_with("Your answer has already been submitted.")

    def test_safe_error_hides_untrusted_value_error_details(self):
        st = Mock()
        _safe_error(st, ValueError("postgres://internal-host/db SQL constraint details"))
        st.error.assert_called_once_with(
            "NeuroSocial could not complete that action. Please try again."
        )

    def test_safe_error_hides_overlong_domain_error(self):
        st = Mock()
        _safe_error(st, PostgresFriendRepositoryError("x" * 181))
        st.error.assert_called_once_with(
            "NeuroSocial could not complete that action. Please try again."
        )

    def test_ui_uses_postgres_service_for_friend_and_game_workflows(self):
        from pathlib import Path
        source = (Path(__file__).resolve().parents[1] / "modules" /
                  "postgres_neurosocial_page.py").read_text(encoding="utf-8")
        required = (
            "search_friend_candidates", "send_friend_request",
            "list_incoming_requests", "accept_friend_request",
            "decline_friend_request", "list_outgoing_requests",
            "cancel_friend_request", "list_friends", "mute_user",
            "unmute_user", "list_muted_users", "create_game_challenge",
            "list_game_sessions", "accept_game_challenge",
            "decline_game_challenge", "block_user", "list_blocked_users",
            "unblock_user", "report_user", "get_game_session",
            "submit_game_answer",
        )
        for name in required:
            self.assertIn(f"services.{name}(", source)
        self.assertIn('"memory_sequence", "attention_search"', source)

    def test_ui_contains_block_report_and_answer_submission_controls(self):
        from pathlib import Path
        source = (Path(__file__).resolve().parents[1] / "modules" /
                  "postgres_neurosocial_page.py").read_text(encoding="utf-8")
        self.assertIn('st.popover("Report")', source)
        self.assertIn('key=f"pg_neurosocial_block_{friend_id}"', source)
        self.assertIn('key=f"pg_neurosocial_unblock_{blocked_id}"', source)
        self.assertIn('services.submit_game_answer(authenticated_context, gid, value)', source)
        self.assertIn('Reveal sequence', source)
        self.assertIn('Hide sequence', source)
        self.assertIn('session.get("my_score") is not None', source)
        self.assertIn('Answer recorded — waiting for your friend to submit.', source)

    def test_postgres_ui_is_not_wired_into_live_app(self):
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        app_source = (root / "app.py").read_text(encoding="utf-8")
        self.assertNotIn("modules.postgres_neurosocial_page", app_source)
        self.assertNotIn("modules.postgres_neurosocial_services", app_source)


if __name__ == "__main__":
    unittest.main()
