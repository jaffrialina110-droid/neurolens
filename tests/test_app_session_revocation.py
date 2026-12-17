import ast
import unittest
from pathlib import Path

from modules.auth_session_guard import (
    resolve_active_auth_session,
    active_session_generation_matches,
    AuthSessionError,
)


ROOT = Path(__file__).resolve().parents[1]
TREE = ast.parse((ROOT / "app.py").read_text(encoding="utf-8"))


def extract_function(name, namespace):
    node = next(
        item for item in TREE.body
        if isinstance(item, ast.FunctionDef) and item.name == name
    )
    exec(compile(ast.Module(body=[node], type_ignores=[]), "app.py", "exec"), namespace)
    return namespace[name]


class Session(dict):
    __getattr__ = dict.__getitem__

    def __setattr__(self, key, value):
        self[key] = value


class AppSessionRevocationTests(unittest.TestCase):
    def setUp(self):
        self.server_accounts = {
            "account-a": {"active": 1, "session_generation": 4},
            "account-b": {"active": 1, "session_generation": 9},
        }
        self.session = Session({
            "authenticated": True,
            "user_id": "account-a",
            "user": {
                "id": "account-a",
                "username": "alice",
                "email": "alice@example.test",
                "display_name": "Alice",
                "role": "user",
            },
            "auth_session_id": "opaque-server-session-token",
            "auth_session_generation": 4,
            "ai_messages": ["private"],
            "private_unlocked": True,
            "private_master_key": "private-key",
            "ebook_pdf_export_bytes": b"%PDF-transient-private-export",
        })
        self.queries = []
        self.warnings = []
        self.st = type(
            "Streamlit",
            (),
            {
                "session_state": self.session,
                "warning": lambda _self, message: self.warnings.append(message),
            },
        )()
        self.current_user = extract_function("current_user", {"st": self.st})
        self.clear_account_data = extract_function(
            "clear_account_scoped_session_data",
            {"st": self.st},
        )
        self.clear_private = lambda: (
            self.session.update({"private_unlocked": False}),
            self.session.pop("private_master_key", None),
        )

        def db_fetch_one(query, values):
            self.queries.append((query, values))
            account = self.server_accounts.get(values[0])
            if account is None:
                return None
            if "SELECT active" in query:
                return {"active": account["active"]}
            if "SELECT session_generation" in query:
                return {"session_generation": account["session_generation"]}
            raise AssertionError("Unexpected query")

        self.require_login = extract_function(
            "require_login",
            {
                "st": self.st,
                "current_user": self.current_user,
                "db_fetch_one": db_fetch_one,
                "resolve_active_auth_session": resolve_active_auth_session,
                "active_session_generation_matches": active_session_generation_matches,
                "AuthSessionError": AuthSessionError,
                "clear_private_session": self.clear_private,
                "clear_account_scoped_session_data": self.clear_account_data,
            },
        )

    def test_valid_session_is_accepted_and_server_state_is_checked(self):
        self.assertTrue(self.require_login())
        self.assertEqual(
            [values for _, values in self.queries],
            [("account-a",), ("account-a",)],
        )

    def test_cached_user_identity_mismatch_fails_closed_before_account_lookup(self):
        self.session["user_id"] = "account-b"
        self.session["user"]["id"] = "account-a"

        self.assertFalse(self.require_login())
        self.assertEqual(self.queries, [])
        self.assertFalse(self.session["authenticated"])
        self.assertIsNone(self.session["user"])
        self.assertIsNone(self.session["user_id"])
        self.assertFalse(self.session["private_unlocked"])
        self.assertNotIn("private_master_key", self.session)
        self.assertEqual(self.session["ai_messages"], [])

    def test_password_change_generation_increment_revokes_all_browser_sessions(self):
        # Two independent browser sessions were issued at generation 4.
        other_browser = Session(dict(self.session))
        self.server_accounts["account-a"]["session_generation"] += 1

        self.assertFalse(self.require_login())
        self.assertFalse(self.session["authenticated"])
        self.assertNotIn("auth_session_id", self.session)
        self.assertNotIn("auth_session_generation", self.session)
        self.assertFalse(self.session["private_unlocked"])
        self.assertNotIn("private_master_key", self.session)
        self.assertEqual(self.session["ai_messages"], [])
        self.assertNotIn("ebook_pdf_export_bytes", self.session)

        # The second browser sees the same authoritative account generation.
        self.session.clear()
        self.session.update(other_browser)
        self.session["authenticated"] = True
        self.session["user_id"] = "account-a"
        self.session["user"] = {
            "id": "account-a",
            "username": "alice",
            "email": "alice@example.test",
            "display_name": "Alice",
            "role": "user",
        }
        self.session["auth_session_id"] = "second-browser-session"
        self.session["auth_session_generation"] = 4
        self.assertFalse(self.require_login())
        self.assertFalse(self.session["authenticated"])

    def test_account_deactivation_revokes_session(self):
        self.server_accounts["account-a"]["active"] = 0
        self.assertFalse(self.require_login())
        self.assertFalse(self.session["authenticated"])
        self.assertNotIn("ebook_pdf_export_bytes", self.session)
        self.assertNotIn("auth_session_id", self.session)
        self.assertFalse(self.session["private_unlocked"])
        self.assertNotIn("private_master_key", self.session)
        self.assertEqual(self.session["ai_messages"], [])

    def test_deactivating_account_a_does_not_revoke_account_b(self):
        # Revoke A, then independently authenticate B against B's server state.
        self.server_accounts["account-a"]["active"] = 0
        self.assertFalse(self.require_login())
        self.assertFalse(self.session["authenticated"])
        self.assertEqual(self.server_accounts["account-b"], {
            "active": 1,
            "session_generation": 9,
        })

        self.session.clear()
        self.session.update({
            "authenticated": True,
            "user_id": "account-b",
            "user": {
                "id": "account-b",
                "username": "bob",
                "email": "bob@example.test",
                "display_name": "Bob",
                "role": "user",
            },
            "auth_session_id": "account-b-independent-session",
            "auth_session_generation": 9,
            "ai_messages": [],
            "private_unlocked": False,
        })

        self.assertTrue(self.require_login())
        self.assertTrue(self.session["authenticated"])
        self.assertEqual(self.session["user_id"], "account-b")
        self.assertEqual(
            [values for _, values in self.queries[-2:]],
            [("account-b",), ("account-b",)],
        )

    def test_missing_or_malformed_session_generation_fails_closed(self):
        for value in (None, True, -1, "4"):
            with self.subTest(value=value):
                self.session["authenticated"] = True
                self.session["auth_session_generation"] = value
                self.assertFalse(self.require_login())
                self.assertFalse(self.session["authenticated"])

    def test_missing_session_reference_fails_closed(self):
        self.session.pop("auth_session_id")
        self.assertFalse(self.require_login())
        self.assertFalse(self.session["authenticated"])

    def test_database_failure_fails_closed(self):
        unavailable = extract_function(
            "require_login",
            {
                "st": self.st,
                "current_user": self.current_user,
                "db_fetch_one": lambda *_args: (_ for _ in ()).throw(OSError("db offline")),
                "resolve_active_auth_session": resolve_active_auth_session,
                "active_session_generation_matches": active_session_generation_matches,
                "AuthSessionError": AuthSessionError,
                "clear_private_session": self.clear_private,
                "clear_account_scoped_session_data": self.clear_account_data,
            },
        )
        self.assertFalse(unavailable())
        self.assertFalse(self.session["authenticated"])


    def test_page_router_revalidates_session_before_rendering_any_page(self):
        events = []
        router = extract_function(
            "neurolens_render_current_page",
            {
                "st": type("Streamlit", (), {
                    "session_state": {"authenticated": True, "page": "Welcome"},
                    "warning": lambda *_args: None,
                    "info": lambda *_args: None,
                })(),
                "require_login": lambda: events.append("session-check") or False,
                "neurolens_find_page_function": lambda _name: lambda: events.append("page-render"),
            },
        )
        router()
        self.assertEqual(events, ["session-check"])

    def test_authenticated_router_stops_when_session_revalidation_fails(self):
        events = []
        router = extract_function(
            "neurolens_render_current_page",
            {
                "st": type("Streamlit", (), {
                    "session_state": {"authenticated": True, "page": "Private Journal"},
                    "warning": lambda *_args: None,
                    "info": lambda *_args: None,
                })(),
                "require_login": lambda: events.append("session-check") or False,
                "neurolens_find_page_function": lambda _name: lambda: events.append("protected-page-render"),
            },
        )
        router()
        self.assertEqual(events, ["session-check"])

    def test_guest_page_router_does_not_require_login(self):
        events = []
        router = extract_function(
            "neurolens_render_current_page",
            {
                "st": type("Streamlit", (), {
                    "session_state": {"authenticated": False, "page": "Welcome"},
                    "warning": lambda *_args: None,
                    "info": lambda *_args: None,
                })(),
                "require_login": lambda: events.append("unexpected-session-check") or False,
                "neurolens_find_page_function": lambda _name: lambda: events.append("page-render"),
            },
        )
        router()
        self.assertEqual(events, ["page-render"])

    def test_router_still_revalidates_when_page_is_not_found(self):
        events = []
        router = extract_function(
            "neurolens_render_current_page",
            {
                "st": type("Streamlit", (), {
                    "session_state": {"authenticated": True, "page": "Unavailable"},
                    "warning": lambda *_args: None,
                    "info": lambda *_args: None,
                })(),
                "require_login": lambda: events.append("session-check") or False,
                "neurolens_find_page_function": lambda _name: None,
            },
        )
        router()
        self.assertEqual(events, ["session-check"])

    def test_generation_lookup_is_scoped_to_authenticated_account(self):
        self.assertTrue(self.require_login())
        self.assertTrue(all(values == ("account-a",) for _, values in self.queries))
        self.assertNotIn("account-b", repr(self.queries))


    def test_account_transition_clears_temporary_personal_content_only(self):
        session = Session({
            "authenticated": True,
            "user_id": "account-a",
            "language": "Roman English",
            "healing_checkins": [{"reflection": "private check-in"}],
            "healing_reflections": [{"answer": "private reflection"}],
            "healing_prompt_answer": "private answer",
            "latest_self_reflection": {"attention": 2},
            "photo_original": b"private-image",
            "photo_edited": b"edited-image",
            "journal_entries": [{"content": "old private journal cache"}],
            "ebook_chapters": [{"content": "old account chapter"}],
            "research_bookmarks": [{"title": "old account bookmark"}],
            "research_results": [{"title": "old account search result"}],
            "challenge_results": [{"score": 99}],
            "lab_results": [{"result": "old account lab"}],
            "appointment_requests": [{"purpose": "old account request"}],
            "ai_messages": [{"role": "user", "content": "old account chat"}],
            "ayna_chat_messages": [{"role": "assistant", "content": "old Ayna reply"}],
            "ayna_conversation_id": "old-account-conversation",
            "research_summary_text": "old account research attachment",
            "ayna_voice_question": b"old voice recording",
            "private_ask_ayna_messages": [{"role": "user", "content": "private"}],
            "private_ask_ayna_conversation_id": "private-conversation",
            "private_ask_ayna_input": "sensitive draft",
            "ai_requests": 8,
            "ai_requests_today": 12,
            "ai_request_date": "2026-12-08",
        })
        fake_st = type("Streamlit", (), {"session_state": session})()
        clear_data = extract_function(
            "clear_account_scoped_session_data",
            {"st": fake_st},
        )

        clear_data()

        for key in (
            "healing_checkins",
            "healing_reflections",
            "healing_prompt_answer",
            "latest_self_reflection",
            "photo_original",
            "photo_edited",
            "journal_entries",
            "ebook_chapters",
            "research_bookmarks",
            "research_results",
            "challenge_results",
            "lab_results",
            "appointment_requests",
            "ai_messages",
            "ayna_chat_messages",
            "ayna_conversation_id",
            "research_summary_text",
            "ayna_voice_question",
            "private_ask_ayna_messages",
            "private_ask_ayna_conversation_id",
            "private_ask_ayna_input",
            "ai_requests",
            "ai_requests_today",
            "ai_request_date",
        ):
            self.assertNotIn(key, session)
        self.assertTrue(session["authenticated"])
        self.assertEqual(session["user_id"], "account-a")
        self.assertEqual(session["language"], "Roman English")

    def test_account_transition_locks_private_vault_and_removes_decrypted_caches(self):
        session = Session({
            "authenticated": True,
            "user_id": "account-a",
            "auth_session_id": "old-session",
            "private_unlocked": True,
            "private_last_activity": "stale",
            "private_master_key": "old-key",
            "private_session_user_id": "account-a",
            "private_session_auth_id": "old-session",
            "journal_entries": [{"content": "private journal"}],
            "ebook_chapters": [{"content": "private chapter"}],
            "private_ask_ayna_messages": [{"content": "private conversation"}],
            "private_ask_ayna_input": "unsent private draft",
            "healing_reflections": [{"answer": "private reflection"}],
            "ebook_pdf_export_bytes": b"private export",
        })
        fake_st = type("Streamlit", (), {"session_state": session})()
        clear_account_data = extract_function(
            "clear_account_scoped_session_data", {"st": fake_st}
        )
        clear_private = extract_function(
            "clear_private_session", {"st": fake_st}
        )

        clear_account_data()
        clear_private()

        self.assertTrue(session["authenticated"])
        self.assertEqual(session["user_id"], "account-a")
        self.assertFalse(session["private_unlocked"])
        self.assertIsNone(session["private_last_activity"])
        for key in (
            "private_master_key",
            "private_session_user_id",
            "private_session_auth_id",
            "journal_entries",
            "ebook_chapters",
            "private_ask_ayna_messages",
            "private_ask_ayna_input",
            "healing_reflections",
            "ebook_pdf_export_bytes",
        ):
            self.assertNotIn(key, session)

    def test_sensitive_session_cleanup_is_wired_to_account_security_events(self):
        expected_functions = {
            "change_account_password",
            "require_login",
            "page_account",
        }
        for function_name in expected_functions:
            node = next(
                item for item in TREE.body
                if isinstance(item, ast.FunctionDef)
                and item.name == function_name
            )
            calls = {
                item.func.id
                for item in ast.walk(node)
                if isinstance(item, ast.Call)
                and isinstance(item.func, ast.Name)
            }
            self.assertIn(
                "clear_account_scoped_session_data",
                calls,
                msg=f"{function_name} must clear transient personal content",
            )


    def test_logout_clears_authentication_and_private_session_bindings(self):
        page = next(
            item for item in TREE.body
            if isinstance(item, ast.FunctionDef) and item.name == "page_account"
        )
        logout_branch = next(
            (
                item for item in ast.walk(page)
                if isinstance(item, ast.If)
                and isinstance(item.test, ast.Call)
                and isinstance(item.test.func, ast.Attribute)
                and item.test.func.attr == "button"
                and item.test.args
                and (
                    (
                        isinstance(item.test.args[0], ast.Constant)
                        and item.test.args[0].value == "Logout"
                    )
                    or (
                        isinstance(item.test.args[0], ast.Call)
                        and isinstance(item.test.args[0].func, ast.Name)
                        and item.test.args[0].func.id == "translate_text"
                        and item.test.args[0].args
                        and isinstance(item.test.args[0].args[0], ast.Constant)
                        and item.test.args[0].args[0].value == "Logout"
                    )
                )
            ),
            None,
        )
        self.assertIsNotNone(logout_branch, "Logout action must remain explicit")

        branch_calls = [
            item for statement in logout_branch.body
            for item in ast.walk(statement)
            if isinstance(item, ast.Call)
        ]
        branch_names = {
            item.func.id for item in branch_calls if isinstance(item.func, ast.Name)
        }
        self.assertIn("logout_current_session", branch_names)

        logout_helper = next(
            item for item in TREE.body
            if isinstance(item, ast.FunctionDef) and item.name == "logout_current_session"
        )
        calls = [item for item in ast.walk(logout_helper) if isinstance(item, ast.Call)]
        called_names = {
            item.func.id for item in calls if isinstance(item.func, ast.Name)
        }
        self.assertIn("clear_account_scoped_session_data", called_names)
        self.assertIn("clear_private_session", called_names)

        popped_keys = {
            item.args[0].value
            for item in calls
            if isinstance(item.func, ast.Attribute)
            and item.func.attr == "pop"
            and item.args
            and isinstance(item.args[0], ast.Constant)
        }
        self.assertIn("auth_session_id", popped_keys)
        self.assertIn("auth_session_generation", popped_keys)

        assignments = [
            item for item in ast.walk(logout_helper)
            if isinstance(item, (ast.Assign, ast.AnnAssign))
        ]
        assigned_values = {
            (target.attr, value.value)
            for item in assignments
            for target in (
                item.targets if isinstance(item, ast.Assign) else [item.target]
            )
            if isinstance(target, ast.Attribute)
            and isinstance(value := item.value, ast.Constant)
        }
        self.assertIn(("authenticated", False), assigned_values)
        self.assertIn(("user", None), assigned_values)
        self.assertIn(("user_id", None), assigned_values)


    def test_logout_then_neurosocial_runtime_rejects_old_session_before_database(self):
        from unittest.mock import MagicMock, Mock, patch
        from modules.postgres_neurosocial_runtime import render_staging_neurosocial

        self.assertTrue(self.require_login())

        environ = {
            "NEUROLENS_ENABLE_POSTGRES_NEUROSOCIAL": "1",
            "NEUROLENS_ENV": "staging",
            "NEUROLENS_STAGING_DATABASE_URL": "postgresql://user:pass@localhost/staging",
        }
        connection = Mock()
        connection_context = MagicMock()
        connection_context.__enter__.return_value = connection
        staging_connection = Mock(return_value=connection_context)
        connector = Mock()

        with patch(
            "modules.postgres_neurosocial_runtime.staging_database_connection",
            staging_connection,
        ), patch(
            "modules.postgres_neurosocial_runtime.render_postgres_neurosocial"
        ) as render:
            first_result = render_staging_neurosocial(
                self.st,
                self.current_user,
                self.session["authenticated"],
                environ=environ,
                connector=connector,
            )
            self.assertEqual(first_result, "rendered")
            staging_connection.assert_called_once()
            render.assert_called_once()

            logout = extract_function(
                "logout_current_session",
                {
                    "st": self.st,
                    "create_audit_log": lambda *_args: None,
                    "clear_account_scoped_session_data": self.clear_account_data,
                    "clear_private_session": self.clear_private,
                },
            )
            logout()

            self.assertFalse(self.session["authenticated"])
            self.assertIsNone(self.current_user())
            second_result = render_staging_neurosocial(
                self.st,
                self.current_user,
                self.session["authenticated"],
                environ=environ,
                connector=connector,
            )

        self.assertEqual(second_result, "unauthenticated")
        staging_connection.assert_called_once()
        self.assertFalse(self.session["authenticated"])
        self.assertNotIn("auth_session_id", self.session)
        self.assertNotIn("auth_session_generation", self.session)


    def test_account_switch_requires_fresh_auth_before_neurosocial_access(self):
        from unittest.mock import MagicMock, Mock, patch
        from modules.postgres_neurosocial_runtime import render_staging_neurosocial

        # Simulate a fresh login in the same browser session as a different account.
        self.session.update({
            "authenticated": True,
            "user_id": "account-b",
            "user": {
                "id": "account-b",
                "username": "bob",
                "email": "bob@example.test",
                "display_name": "Bob",
                "role": "user",
            },
            "auth_session_id": "fresh-account-b-session",
            "auth_session_generation": 9,
        })
        self.assertTrue(self.require_login())
        self.assertEqual(self.current_user()["id"], "account-b")

        environ = {
            "NEUROLENS_ENABLE_POSTGRES_NEUROSOCIAL": "1",
            "NEUROLENS_ENV": "staging",
            "NEUROLENS_STAGING_DATABASE_URL": "postgresql://user:pass@localhost/staging",
        }
        connection = Mock()
        connection_context = MagicMock()
        connection_context.__enter__.return_value = connection
        staging_connection = Mock(return_value=connection_context)

        with patch(
            "modules.postgres_neurosocial_runtime.staging_database_connection",
            staging_connection,
        ), patch(
            "modules.postgres_neurosocial_runtime.render_postgres_neurosocial"
        ) as render:
            result = render_staging_neurosocial(
                self.st,
                self.current_user,
                self.session["authenticated"],
                environ=environ,
                connector=Mock(),
            )

        self.assertEqual(result, "rendered")
        staging_connection.assert_called_once()
        context = render.call_args.args[3]
        self.assertEqual(context.legacy_user_id, "account-b")
        self.assertTrue(self.session["authenticated"])


    def test_successful_login_clears_previous_account_data_before_binding_new_identity(self):
        page = next(
            item for item in TREE.body
            if isinstance(item, ast.FunctionDef) and item.name == "page_account"
        )
        login_branch = next(
            (
                item for item in ast.walk(page)
                if isinstance(item, ast.If)
                and isinstance(item.test, ast.Call)
                and isinstance(item.test.func, ast.Attribute)
                and item.test.func.attr == "button"
                and item.test.args
                and isinstance(item.test.args[0], ast.Call)
                and isinstance(item.test.args[0].func, ast.Name)
                and item.test.args[0].func.id == "translate_text"
                and item.test.args[0].args
                and isinstance(item.test.args[0].args[0], ast.Constant)
                and item.test.args[0].args[0].value == "Login"
            ),
            None,
        )
        self.assertIsNotNone(login_branch, "Login action must remain explicit")

        successful_login = next(
            (
                item for item in ast.walk(login_branch)
                if isinstance(item, ast.If)
                and isinstance(item.test, ast.Name)
                and item.test.id == "user"
                and any(
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id == "clear_account_scoped_session_data"
                    for statement in item.body
                    for node in ast.walk(statement)
                )
            ),
            None,
        )
        self.assertIsNotNone(successful_login, "Successful login must clear old account data")

        body = successful_login.body
        def statement_index_for_call(name):
            return next(
                index for index, statement in enumerate(body)
                if any(
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id == name
                    for node in ast.walk(statement)
                )
            )

        account_cleanup_index = statement_index_for_call("clear_account_scoped_session_data")
        private_cleanup_index = statement_index_for_call("clear_private_session")
        identity_assignment_indices = [
            index for index, statement in enumerate(body)
            if isinstance(statement, (ast.Assign, ast.AnnAssign))
            and any(
                isinstance(target, ast.Attribute)
                and target.attr in ("authenticated", "user", "user_id")
                for target in (
                    statement.targets if isinstance(statement, ast.Assign)
                    else [statement.target]
                )
            )
        ]
        self.assertTrue(identity_assignment_indices, "Login must bind the new account identity")
        first_identity_binding = min(identity_assignment_indices)
        self.assertLess(account_cleanup_index, first_identity_binding)
        self.assertLess(private_cleanup_index, first_identity_binding)


if __name__ == "__main__":
    unittest.main()
