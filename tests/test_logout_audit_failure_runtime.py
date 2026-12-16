import ast
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "app.py").read_text(encoding="utf-8")
TREE = ast.parse(SOURCE)


def extract_function(name, namespace):
    node = next(
        item for item in TREE.body
        if isinstance(item, ast.FunctionDef) and item.name == name
    )
    exec(compile(ast.Module(body=[node], type_ignores=[]), "app.py", "exec"), namespace)
    return namespace[name]


class Session(dict):
    def __getattr__(self, key):
        try:
            return self[key]
        except KeyError as error:
            raise AttributeError(key) from error

    def __setattr__(self, key, value):
        self[key] = value


class LogoutAuditFailureRuntimeTests(unittest.TestCase):
    def test_audit_failure_never_prevents_logout_or_private_cleanup(self):
        session = Session({
            "authenticated": True,
            "user_id": "user-1",
            "user": {"id": "user-1"},
            "auth_session_id": "session-secret",
            "auth_session_generation": 4,
            "private_unlocked": True,
            "private_master_key": "master-secret",
            "ai_messages": ["private chat"],
            "healing_checkins": [{"note": "private reflection"}],
        })
        calls = []

        def fail_audit(user_id, action):
            calls.append(("audit", user_id, action))
            raise RuntimeError("simulated audit outage")

        def clear_account_data():
            calls.append(("account_cleanup",))
            session.pop("healing_checkins", None)
            session["ai_messages"] = []

        def clear_private():
            calls.append(("private_cleanup",))
            session["private_unlocked"] = False
            session.pop("private_master_key", None)

        logout = extract_function(
            "logout_current_session",
            {
                "st": type("Streamlit", (), {"session_state": session})(),
                "create_audit_log": fail_audit,
                "clear_account_scoped_session_data": clear_account_data,
                "clear_private_session": clear_private,
            },
        )

        logout()

        self.assertEqual(calls, [
            ("audit", "user-1", "logout"),
            ("account_cleanup",),
            ("private_cleanup",),
        ])
        self.assertFalse(session["authenticated"])
        self.assertIsNone(session["user"])
        self.assertIsNone(session["user_id"])
        self.assertNotIn("auth_session_id", session)
        self.assertNotIn("auth_session_generation", session)
        self.assertFalse(session["private_unlocked"])
        self.assertNotIn("private_master_key", session)
        self.assertEqual(session["ai_messages"], [])
        self.assertNotIn("healing_checkins", session)


    def test_account_cleanup_failure_still_locks_vault_and_revokes_auth(self):
        session = Session({
            "authenticated": True, "user_id": "user-2", "user": {"id": "user-2"},
            "auth_session_id": "session-2", "auth_session_generation": 7,
            "private_unlocked": True, "private_master_key": "master-2",
            "ai_messages": ["private chat"],
            "healing_checkins": [{"note": "private reflection"}],
        })
        calls = []

        def fail_account_cleanup():
            calls.append("account_cleanup")
            raise RuntimeError("simulated account cache failure")

        def clear_private():
            calls.append("private_cleanup")
            session["private_unlocked"] = False
            session.pop("private_master_key", None)

        logout = extract_function(
            "logout_current_session",
            {
                "st": type("Streamlit", (), {"session_state": session})(),
                "create_audit_log": lambda *_args: None,
                "clear_account_scoped_session_data": fail_account_cleanup,
                "clear_private_session": clear_private,
            },
        )
        logout()

        self.assertEqual(calls, ["account_cleanup", "private_cleanup"])
        self.assertNotIn("healing_checkins", session)
        self.assertEqual(session["ai_messages"], [])
        self.assertFalse(session["private_unlocked"])
        self.assertNotIn("private_master_key", session)
        self.assertFalse(session["authenticated"])
        self.assertIsNone(session["user"])
        self.assertIsNone(session["user_id"])
        self.assertNotIn("auth_session_id", session)
        self.assertNotIn("auth_session_generation", session)

    def test_private_cleanup_failure_still_drops_master_key_and_revokes_auth(self):
        session = Session({
            "authenticated": True, "user_id": "user-3", "user": {"id": "user-3"},
            "auth_session_id": "session-3", "auth_session_generation": 8,
            "private_unlocked": True, "private_master_key": "master-3",
            "private_session_user_id": "user-3", "private_session_auth_id": "session-3",
            "private_ask_ayna_messages": ["sensitive"], "ai_messages": ["private chat"],
        })
        calls = []

        def clear_account_data():
            calls.append("account_cleanup")
            session["ai_messages"] = []

        def fail_private_cleanup():
            calls.append("private_cleanup")
            raise RuntimeError("simulated vault cleanup failure")

        logout = extract_function(
            "logout_current_session",
            {
                "st": type("Streamlit", (), {"session_state": session})(),
                "create_audit_log": lambda *_args: None,
                "clear_account_scoped_session_data": clear_account_data,
                "clear_private_session": fail_private_cleanup,
            },
        )
        logout()

        self.assertEqual(calls, ["account_cleanup", "private_cleanup"])
        self.assertFalse(session["private_unlocked"])
        self.assertIsNone(session["private_last_activity"])
        for key in (
            "private_master_key", "private_session_user_id",
            "private_session_auth_id", "private_ask_ayna_messages",
        ):
            self.assertNotIn(key, session)
        self.assertFalse(session["authenticated"])
        self.assertIsNone(session["user"])
        self.assertIsNone(session["user_id"])
        self.assertNotIn("auth_session_id", session)
        self.assertNotIn("auth_session_generation", session)
        self.assertEqual(session["ai_messages"], [])


if __name__ == "__main__":
    unittest.main()
