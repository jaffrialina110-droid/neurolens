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


if __name__ == "__main__":
    unittest.main()
