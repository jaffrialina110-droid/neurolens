"""Runtime tests for account-scoped SQL identifier validation."""
import ast
import unittest
from pathlib import Path
from types import SimpleNamespace


ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "app.py").read_text(encoding="utf-8")
TREE = ast.parse(SOURCE)


def load_user_data_query(namespace):
    node = next(
        item for item in TREE.body
        if isinstance(item, ast.FunctionDef) and item.name == "user_data_query"
    )
    module = ast.Module(body=[node], type_ignores=[])
    ast.fix_missing_locations(module)
    exec(compile(module, "app.py", "exec"), namespace)


class UserDataQuerySecurityTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.authenticated = True
        self.namespace = {
            "st": SimpleNamespace(
                session_state=SimpleNamespace(user_id="member-A")
            ),
            "require_login": lambda: self.authenticated,
            "db_fetch_all": lambda query, values=(): (
                self.calls.append((query, values)) or [{"id": 1}]
            ),
        }
        load_user_data_query(self.namespace)

    def test_valid_query_uses_fixed_projection_and_account_scope(self):
        result = self.namespace["user_data_query"]("research_bookmarks")
        self.assertEqual(result, [{"id": 1}])
        self.assertEqual(len(self.calls), 1)
        query, values = self.calls[0]
        normalized = " ".join(query.lower().split())
        self.assertIn("select * from research_bookmarks", normalized)
        self.assertIn("where user_id = ?", normalized)
        self.assertNotIn("select * from research_bookmarks where user_id = 'member-a'", normalized)
        self.assertEqual(values, ("member-A",))

    def test_caller_controlled_sql_projection_is_rejected_before_database(self):
        malicious = (
            "email FROM users; DROP TABLE users; --",
            "*, (SELECT password_hash FROM users)",
            "",
            None,
        )
        for projection in malicious:
            with self.subTest(projection=projection):
                self.assertEqual(
                    self.namespace["user_data_query"](
                        "research_bookmarks", projection
                    ),
                    [],
                )
        self.assertEqual(self.calls, [])

    def test_non_string_or_unapproved_table_is_rejected_before_database(self):
        for table in ([], {}, None, "users", "research_bookmarks; DROP TABLE users"):
            with self.subTest(table=repr(table)):
                self.assertEqual(self.namespace["user_data_query"](table), [])
        self.assertEqual(self.calls, [])

    def test_unauthenticated_query_does_not_reach_database(self):
        self.authenticated = False
        self.assertEqual(
            self.namespace["user_data_query"]("research_bookmarks"),
            [],
        )
        self.assertEqual(self.calls, [])

    def test_missing_or_malformed_session_user_id_fails_closed(self):
        for user_id in (None, "", 123):
            with self.subTest(user_id=user_id):
                self.namespace["st"].session_state.user_id = user_id
                self.assertEqual(
                    self.namespace["user_data_query"]("research_bookmarks"),
                    [],
                )
        self.assertEqual(self.calls, [])

    def test_missing_session_user_id_fails_closed_without_raising(self):
        del self.namespace["st"].session_state.user_id
        self.assertEqual(
            self.namespace["user_data_query"]("research_bookmarks"),
            [],
        )
        self.assertEqual(self.calls, [])

    def test_database_read_failure_fails_closed_without_exposing_exception(self):
        self.namespace["db_fetch_all"] = lambda *_args, **_kwargs: (
            _ for _ in ()
        ).throw(RuntimeError("synthetic database outage"))
        self.assertEqual(
            self.namespace["user_data_query"]("research_bookmarks"),
            [],
        )


if __name__ == "__main__":
    unittest.main()
