import ast
from pathlib import Path
from types import SimpleNamespace
import unittest


class SessionState(dict):
    __getattr__ = dict.__getitem__

    def __setattr__(self, key, value):
        self[key] = value


class EbookPdfSessionLifecycleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = Path(__file__).resolve().parents[1].joinpath("app.py").read_text(
            encoding="utf-8"
        )
        cls.tree = ast.parse(cls.source)
        cls.functions = {
            node.name: node for node in cls.tree.body
            if isinstance(node, ast.FunctionDef)
        }

    def run_app_function(self, name, session):
        function = self.functions[name]
        namespace = {"st": SimpleNamespace(session_state=session)}
        module = ast.Module(body=[function], type_ignores=[])
        ast.fix_missing_locations(module)
        exec(compile(module, "app.py", "exec"), namespace)
        return namespace[name]()

    def test_vault_lock_discards_transient_plaintext_pdf_at_runtime(self):
        session = SessionState(
            private_unlocked=True,
            private_last_activity="recent",
            private_master_key="temporary-key",
            private_session_user_id="account-a",
            private_session_auth_id="auth-a",
            ebook_unlock_pin="123456",
            ebook_pdf_export_bytes=b"%PDF-private-content",
        )

        self.run_app_function("clear_private_session", session)

        self.assertFalse(session["private_unlocked"])
        for key in (
            "private_master_key",
            "private_session_user_id",
            "private_session_auth_id",
            "ebook_unlock_pin",
            "ebook_pdf_export_bytes",
        ):
            self.assertNotIn(key, session)

    def test_account_change_discards_transient_plaintext_pdf_at_runtime(self):
        session = SessionState(
            authenticated=True,
            user_id="account-a",
            ebook_pdf_export_bytes=b"%PDF-private-content",
            healing_checkins=[{"private": True}],
            photo_original=b"private-image",
        )

        self.run_app_function("clear_account_scoped_session_data", session)

        for key in (
            "ebook_pdf_export_bytes",
            "healing_checkins",
            "photo_original",
        ):
            self.assertNotIn(key, session)
        self.assertTrue(session["authenticated"])
        self.assertEqual(session["user_id"], "account-a")

    def test_pdf_download_is_persisted_across_reruns_and_rendered(self):
        function = self.functions["page_personal_ebook"]
        assignments = [
            node for node in ast.walk(function)
            if isinstance(node, ast.Assign)
            and isinstance(node.value, ast.Name)
            and node.value.id == "pdf_data"
        ]
        self.assertTrue(assignments)
        source_segment = ast.get_source_segment(self.source, function)
        self.assertIn('st.session_state["ebook_pdf_export_bytes"] = pdf_data', source_segment)
        self.assertIn('st.session_state.get("ebook_pdf_export_bytes")', source_segment)
        self.assertIn("st.download_button(", source_segment)

    def test_chapter_save_and_delete_invalidate_previous_pdf(self):
        function = self.functions["page_personal_ebook"]
        source_segment = ast.get_source_segment(self.source, function)
        self.assertGreaterEqual(
            source_segment.count('st.session_state.pop("ebook_pdf_export_bytes", None)'),
            2,
        )


if __name__ == "__main__":
    unittest.main()
