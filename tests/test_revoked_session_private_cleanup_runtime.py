"""Runtime tests for clearing private data when an account session is revoked."""

import ast
import unittest
from pathlib import Path

from modules.auth_session_guard import (
    AuthSessionError,
    active_session_generation_matches,
    resolve_active_auth_session,
)


ROOT = Path(__file__).resolve().parents[1]
TREE = ast.parse((ROOT / "app.py").read_text(encoding="utf-8"))


def extract_function(name, namespace):
    node = next(
        item for item in TREE.body
        if isinstance(item, ast.FunctionDef) and item.name == name
    )
    module = ast.Module(body=[node], type_ignores=[])
    ast.fix_missing_locations(module)
    exec(compile(module, "app.py", "exec"), namespace)
    return namespace[name]


class Session(dict):
    __getattr__ = dict.__getitem__

    def __setattr__(self, key, value):
        self[key] = value


class RevokedSessionPrivateCleanupTests(unittest.TestCase):
    def setUp(self):
        self.session = Session({
            "authenticated": True,
            "user_id": "legacy-text-account-A",
            "user": {
                "id": "legacy-text-account-A",
                "username": "alice",
                "email": "alice@example.test",
                "display_name": "Alice",
                "role": "user",
            },
            "auth_session_id": "revoked-browser-session",
            "auth_session_generation": 8,
            "ai_messages": [{"content": "private conversation"}],
            "private_unlocked": True,
            "private_last_activity": "synthetic",
            "private_master_key": "secret-master-key",
            "private_session_user_id": "legacy-text-account-A",
            "private_session_auth_id": "revoked-browser-session",
            "journal_entries": [{"content": "decrypted journal"}],
            "ebook_chapters": [{"content": "decrypted chapter"}],
            "ebook_pdf_export_bytes": b"temporary plaintext PDF",
            "private_ask_ayna_messages": [{"content": "private chat"}],
            "private_ask_ayna_input": "sensitive draft",
            "healing_checkins": [{"reflection": "private check-in"}],
            "healing_reflections": [{"answer": "private reflection"}],
            "journal_unlock_pin": "123456",
            "journal_recovery_code": "one-time-code",
            "photo_original": b"private image",
            "research_results": [{"title": "account-specific result"}],
        })
        self.warnings = []
        self.st = type("Streamlit", (), {
            "session_state": self.session,
            "warning": lambda _self, message: self.warnings.append(message),
        })()
        self.clear_private = extract_function(
            "clear_private_session", {"st": self.st}
        )
        self.clear_account_data = extract_function(
            "clear_account_scoped_session_data", {"st": self.st}
        )
        self.current_user = extract_function(
            "current_user", {"st": self.st}
        )

        def db_fetch_one(query, values):
            self.assertEqual(values, ("legacy-text-account-A",))
            if "SELECT active" in query:
                return {"active": 1}
            if "SELECT session_generation" in query:
                # The server generation has advanced since this browser logged in.
                return {"session_generation": 9}
            raise AssertionError("Unexpected account-state query")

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

    def test_revoked_generation_logs_out_and_clears_private_and_account_data(self):
        self.assertFalse(self.require_login())

        self.assertFalse(self.session["authenticated"])
        self.assertIsNone(self.session["user"])
        self.assertIsNone(self.session["user_id"])
        self.assertNotIn("auth_session_id", self.session)
        self.assertNotIn("auth_session_generation", self.session)
        self.assertFalse(self.session["private_unlocked"])
        self.assertIsNone(self.session["private_last_activity"])

        for key in (
            "private_master_key",
            "private_session_user_id",
            "private_session_auth_id",
            "journal_entries",
            "ebook_chapters",
            "ebook_pdf_export_bytes",
            "private_ask_ayna_messages",
            "private_ask_ayna_input",
            "healing_checkins",
            "healing_reflections",
            "journal_unlock_pin",
            "journal_recovery_code",
            "photo_original",
            "research_results",
        ):
            with self.subTest(key=key):
                self.assertNotIn(key, self.session)

        self.assertEqual(self.session["ai_messages"], [])
        self.assertEqual(
            self.warnings,
            ["Your login session is no longer valid. Please log in again."],
        )
        self.assertNotIn("secret-master-key", repr(self.warnings))
        self.assertNotIn("decrypted journal", repr(self.warnings))


if __name__ == "__main__":
    unittest.main()
