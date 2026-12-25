"""Ensure private-vault database lookup failures are handled safely."""

import ast
import unittest
from pathlib import Path


class PrivateVaultLookupErrorHandlingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = (
            Path(__file__).resolve().parents[1] / "app.py"
        ).read_text(encoding="utf-8")
        tree = ast.parse(source)
        cls.functions = {
            node.name: node
            for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name in {"create_private_vault", "unlock_private_vault", "recover_private_vault", "page_private_journal"}
        }

    def test_both_lookup_paths_have_exception_boundaries(self):
        self.assertEqual(
            set(self.functions),
            {"create_private_vault", "unlock_private_vault", "recover_private_vault", "page_private_journal"},
        )
        for name, function in self.functions.items():
            if name == "page_private_journal":
                continue
            calls = [
                node for node in ast.walk(function)
                if isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "db_fetch_one"
            ]
            self.assertEqual(len(calls), 1, name)
            protected = any(
                isinstance(node, ast.Try)
                and any(
                    call in list(ast.walk(statement))
                    for statement in node.body
                    for call in calls
                )
                and any(
                    isinstance(handler.type, ast.Name)
                    and handler.type.id == "Exception"
                    for handler in node.handlers
                )
                for node in ast.walk(function)
            )
            self.assertTrue(protected, f"{name} lookup is not protected")


    def test_private_journal_page_protects_vault_and_entry_reads(self):
        page = self.functions["page_private_journal"]
        calls = [
            node for node in ast.walk(page)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in {"db_fetch_one", "get_private_journal_entries"}
        ]
        self.assertEqual(
            {node.func.id for node in calls},
            {"db_fetch_one", "get_private_journal_entries"},
        )
        for call in calls:
            protected = any(
                isinstance(node, ast.Try)
                and any(
                    call in list(ast.walk(statement))
                    for statement in node.body
                )
                and any(
                    isinstance(handler.type, ast.Attribute)
                    and isinstance(handler.type.value, ast.Name)
                    and handler.type.value.id == "sqlite3"
                    and handler.type.attr == "Error"
                    for handler in node.handlers
                )
                for node in ast.walk(page)
            )
            self.assertTrue(
                protected,
                f"{call.func.id} is not protected by sqlite3.Error handling",
            )

        source = Path(__file__).resolve().parents[1].joinpath("app.py").read_text(encoding="utf-8")
        page_source = ast.get_source_segment(source, page)
        self.assertEqual(
            page_source.count("Private Journal is temporarily unavailable."),
            2,
        )

    def test_lookup_errors_use_fixed_generic_messages(self):
        unlock = ast.get_source_segment(
            Path(__file__).resolve().parents[1].joinpath("app.py").read_text(encoding="utf-8"),
            self.functions["unlock_private_vault"],
        )
        recovery = ast.get_source_segment(
            Path(__file__).resolve().parents[1].joinpath("app.py").read_text(encoding="utf-8"),
            self.functions["recover_private_vault"],
        )
        self.assertIn("Private journal is temporarily unavailable.", unlock)
        creation = ast.get_source_segment(
            Path(__file__).resolve().parents[1].joinpath("app.py").read_text(encoding="utf-8"),
            self.functions["create_private_vault"],
        )
        self.assertIn("Private journal is temporarily unavailable.", creation)
        self.assertIn("Private journal is temporarily unavailable.", recovery)
        self.assertNotIn("except Exception as", unlock)
        self.assertNotIn("except Exception as", recovery)
        self.assertNotIn("except Exception as", creation)


if __name__ == "__main__":
    unittest.main()
