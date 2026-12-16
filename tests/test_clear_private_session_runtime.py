"""Runtime regression tests for clearing the legacy private-vault session."""

import ast
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "app.py").read_text(encoding="utf-8")


class Session(dict):
    __getattr__ = dict.__getitem__

    def __setattr__(self, key, value):
        self[key] = value


def production_clear_private_session(session):
    tree = ast.parse(SOURCE, filename="app.py")
    function = next(
        node for node in tree.body
        if isinstance(node, ast.FunctionDef)
        and node.name == "clear_private_session"
    )
    namespace = {
        "st": type("Streamlit", (), {"session_state": session})(),
    }
    module = ast.Module(body=[function], type_ignores=[])
    ast.fix_missing_locations(module)
    exec(compile(module, "app.py", "exec"), namespace)
    return namespace["clear_private_session"]


class ClearPrivateSessionRuntimeTests(unittest.TestCase):
    def test_lock_discards_private_keys_caches_and_transient_exports(self):
        session = Session({
            "authenticated": True,
            "user_id": "legacy-text-account-A",
            "user": {"id": "legacy-text-account-A"},
            "auth_session_id": "active-auth-session",
            "auth_session_generation": 3,
            "language": "Roman English",
            "private_unlocked": True,
            "private_last_activity": "synthetic-time",
            "private_master_key": "secret-master-key",
            "private_session_user_id": "legacy-text-account-A",
            "private_session_auth_id": "active-auth-session",
            "ebook_unlock_pin": "123456",
            "private_new_recovery_code": "one-time-recovery",
            "journal_recovery_code": "recovery-input",
            "journal_recovery_new_pin": "654321",
            "journal_unlock_pin": "111111",
            "ebook_pdf_export_bytes": b"temporary-private-pdf",
            "journal_entries": [{"content": "decrypted journal"}],
            "ebook_chapters": [{"content": "decrypted chapter"}],
            "private_ask_ayna_messages": [{"content": "private chat"}],
            "private_ask_ayna_conversation_id": "private-conversation",
            "private_ask_ayna_input": "private draft",
            "private_ask_ayna_history_selector": "private history",
            "private_ask_ayna_gemini_consent": True,
            "private_ask_ayna_pending_reply": "private reply",
            "healing_checkins": [{"reflection": "private check-in"}],
            "healing_reflections": [{"answer": "private reflection"}],
            "healing_prompt_answer": "private answer",
            "latest_self_reflection": {"attention": 2},
        })

        production_clear_private_session(session)()

        self.assertFalse(session["private_unlocked"])
        self.assertIsNone(session["private_last_activity"])
        for key in (
            "private_master_key",
            "private_session_user_id",
            "private_session_auth_id",
            "ebook_unlock_pin",
            "private_new_recovery_code",
            "journal_recovery_code",
            "journal_recovery_new_pin",
            "journal_unlock_pin",
            "ebook_pdf_export_bytes",
            "journal_entries",
            "ebook_chapters",
            "private_ask_ayna_messages",
            "private_ask_ayna_conversation_id",
            "private_ask_ayna_input",
            "private_ask_ayna_history_selector",
            "private_ask_ayna_gemini_consent",
            "private_ask_ayna_pending_reply",
            "healing_checkins",
            "healing_reflections",
            "healing_prompt_answer",
            "latest_self_reflection",
        ):
            with self.subTest(key=key):
                self.assertNotIn(key, session)

        # Locking the vault does not itself log the user out.
        self.assertTrue(session["authenticated"])
        self.assertEqual(session["user_id"], "legacy-text-account-A")
        self.assertEqual(session["auth_session_id"], "active-auth-session")
        self.assertEqual(session["auth_session_generation"], 3)
        self.assertEqual(session["language"], "Roman English")


if __name__ == "__main__":
    unittest.main()
