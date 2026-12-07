import ast
from pathlib import Path
import unittest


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

    def test_vault_lock_discards_transient_plaintext_pdf(self):
        function = self.functions["clear_private_session"]
        calls = [
            node for node in ast.walk(function)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "pop"
            and node.args
            and isinstance(node.args[0], ast.Constant)
        ]
        keys = [node.args[0].value for node in calls]
        self.assertIn("ebook_pdf_export_bytes", keys)

    def test_account_change_discards_transient_plaintext_pdf(self):
        function = self.functions["clear_account_scoped_session_data"]
        keys = [
            node.args[0].value for node in ast.walk(function)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "pop"
            and node.args
            and isinstance(node.args[0], ast.Constant)
        ]
        self.assertIn("ebook_pdf_export_bytes", keys)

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
