import ast
from pathlib import Path
import unittest


class EbookPdfExportGuardTests(unittest.TestCase):
    def test_pdf_export_revalidates_login_and_private_vault_before_build(self):
        source = Path(__file__).resolve().parents[1].joinpath("app.py").read_text(
            encoding="utf-8"
        )
        tree = ast.parse(source)
        function = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "create_ebook_pdf"
        )
        calls = []
        for node in ast.walk(function):
            if isinstance(node, ast.Call):
                name = (
                    node.func.id if isinstance(node.func, ast.Name)
                    else node.func.attr if isinstance(node.func, ast.Attribute)
                    else None
                )
                if name in {
                    "require_login",
                    "private_session_master_key",
                    "build_ebook_pdf",
                }:
                    calls.append((node.lineno, name))
        calls.sort()
        names = [name for _, name in calls]
        self.assertIn("require_login", names)
        self.assertIn("private_session_master_key", names)
        self.assertIn("build_ebook_pdf", names)
        self.assertLess(names.index("require_login"), names.index("build_ebook_pdf"))
        self.assertLess(
            names.index("private_session_master_key"),
            names.index("build_ebook_pdf"),
        )


if __name__ == "__main__":
    unittest.main()
