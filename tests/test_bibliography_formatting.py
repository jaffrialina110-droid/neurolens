"""Regression tests for simplified bibliography formatting."""

import ast
import re
import unittest
from pathlib import Path


class BibliographyFormattingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(source.read_text(encoding="utf-8"))
        wanted = {
            "_normalise_reference_identifier",
            "_display_reference_identifier",
            "_format_reference_style",
        }
        nodes = [
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name in wanted
        ]
        namespace = {"re": re}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(source), "exec"), namespace)
        cls.format_references = staticmethod(namespace["_format_reference_style"])

    def test_apa_like_preview_uses_resolver_link(self):
        preview, error = self.format_references(
            "Smith, J.; 2024; Brain networks; Journal; 10.1000/ABC",
            "APA-like",
        )
        self.assertEqual(error, "")
        self.assertIn("https://doi.org/10.1000/abc", preview)
        self.assertTrue(preview.startswith("Smith, J. (2024)."))

    def test_vancouver_preview_numbers_entries(self):
        entries = chr(10).join([
            "Smith, J.; 2024; Brain networks; Journal; PMID: 12345",
            "Jones, A.; 2022; Memory systems; Review; https://example.org/paper",
        ])
        preview, error = self.format_references(entries, "Vancouver-like")
        self.assertEqual(error, "")
        self.assertTrue(preview.startswith("1. Smith, J."))
        self.assertIn(chr(10) + "2. Jones, A.", preview)
        self.assertIn("https://pubmed.ncbi.nlm.nih.gov/12345/", preview)

    def test_incomplete_record_returns_actionable_error(self):
        preview, error = self.format_references(
            "Smith, J.; 2024; Brain networks",
            "APA-like",
        )
        self.assertEqual(preview, "")
        self.assertIn("incomplete reference records", error)


if __name__ == "__main__":
    unittest.main()
