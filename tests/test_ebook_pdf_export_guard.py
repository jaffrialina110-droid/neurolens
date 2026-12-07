import ast
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch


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

    def test_locked_vault_never_invokes_pdf_builder(self):
        source = Path(__file__).resolve().parents[1].joinpath("app.py").read_text(
            encoding="utf-8"
        )
        tree = ast.parse(source)
        function = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "create_ebook_pdf"
        )
        module = ast.Module(body=[function], type_ignores=[])
        namespace = {
            "require_login": lambda: True,
            "private_session_master_key": lambda: None,
        }
        exec(compile(module, "app.py", "exec"), namespace)

        builder_calls = []
        pdf_module = types.ModuleType("modules.ebook_pdf")
        pdf_module.build_ebook_pdf = (
            lambda *args: builder_calls.append(args) or b"unexpected"
        )
        with patch.dict(sys.modules, {"modules.ebook_pdf": pdf_module}):
            result = namespace["create_ebook_pdf"]("Private title", [])

        self.assertIsNone(result)
        self.assertEqual(builder_calls, [])

    def test_logged_out_user_never_checks_or_exports_private_pdf(self):
        source = Path(__file__).resolve().parents[1].joinpath("app.py").read_text(
            encoding="utf-8"
        )
        tree = ast.parse(source)
        function = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "create_ebook_pdf"
        )
        module = ast.Module(body=[function], type_ignores=[])
        key_checks = []
        namespace = {
            "require_login": lambda: False,
            "private_session_master_key": lambda: key_checks.append(True),
        }
        exec(compile(module, "app.py", "exec"), namespace)

        builder_calls = []
        pdf_module = types.ModuleType("modules.ebook_pdf")
        pdf_module.build_ebook_pdf = (
            lambda *args: builder_calls.append(args) or b"unexpected"
        )
        with patch.dict(sys.modules, {"modules.ebook_pdf": pdf_module}):
            result = namespace["create_ebook_pdf"]("Private title", [])

        self.assertIsNone(result)
        self.assertEqual(key_checks, [])
        self.assertEqual(builder_calls, [])


    def test_unlocked_owner_can_export_and_builder_receives_owner_name(self):
        source = Path(__file__).resolve().parents[1].joinpath("app.py").read_text(
            encoding="utf-8"
        )
        tree = ast.parse(source)
        function = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "create_ebook_pdf"
        )
        module = ast.Module(body=[function], type_ignores=[])
        session = types.SimpleNamespace(
            session_state={"user": {"display_name": "Alice"}}
        )
        namespace = {
            "require_login": lambda: True,
            "private_session_master_key": lambda: b"active-owner-key",
            "st": session,
        }
        exec(compile(module, "app.py", "exec"), namespace)

        builder_calls = []
        pdf_module = types.ModuleType("modules.ebook_pdf")
        pdf_module.build_ebook_pdf = (
            lambda *args: builder_calls.append(args) or b"%PDF-test"
        )
        chapters = [{"title": "Private chapter", "content": "Owner content"}]
        with patch.dict(sys.modules, {"modules.ebook_pdf": pdf_module}):
            result = namespace["create_ebook_pdf"]("Private book", chapters)

        self.assertEqual(result, b"%PDF-test")
        self.assertEqual(
            builder_calls,
            [("Private book", chapters, "Alice")],
        )



    def test_invalid_export_input_returns_none_without_page_crash(self):
        source = Path(__file__).resolve().parents[1].joinpath("app.py").read_text(
            encoding="utf-8"
        )
        tree = ast.parse(source)
        function = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "create_ebook_pdf"
        )
        module = ast.Module(body=[function], type_ignores=[])
        namespace = {
            "require_login": lambda: True,
            "private_session_master_key": lambda: b"active-owner-key",
            "st": types.SimpleNamespace(
                session_state={"user": {"display_name": "Alice"}}
            ),
        }
        exec(compile(module, "app.py", "exec"), namespace)

        pdf_module = types.ModuleType("modules.ebook_pdf")

        def reject_oversized_input(*_args):
            raise ValueError("oversized export")

        pdf_module.build_ebook_pdf = reject_oversized_input
        with patch.dict(sys.modules, {"modules.ebook_pdf": pdf_module}):
            result = namespace["create_ebook_pdf"]("Private book", [])

        self.assertIsNone(result)


    def test_pdf_library_failure_returns_none_without_page_crash(self):
        source = Path(__file__).resolve().parents[1].joinpath("app.py").read_text(
            encoding="utf-8"
        )
        tree = ast.parse(source)
        function = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "create_ebook_pdf"
        )
        module = ast.Module(body=[function], type_ignores=[])
        namespace = {
            "require_login": lambda: True,
            "private_session_master_key": lambda: b"active-owner-key",
            "st": types.SimpleNamespace(
                session_state={"user": {"display_name": "Alice"}}
            ),
        }
        exec(compile(module, "app.py", "exec"), namespace)

        pdf_module = types.ModuleType("modules.ebook_pdf")

        def fail_during_render(*_args):
            raise RuntimeError("PDF layout failure")

        pdf_module.build_ebook_pdf = fail_during_render
        with patch.dict(sys.modules, {"modules.ebook_pdf": pdf_module}):
            result = namespace["create_ebook_pdf"]("Private book", [])

        self.assertIsNone(result)


if __name__ == "__main__":
    unittest.main()
