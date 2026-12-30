"""Tests for RIS bibliography export."""

import ast
import re
import unittest
from pathlib import Path


class RISExportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(source.read_text(encoding="utf-8"))
        wanted = {"_normalise_reference_identifier", "_format_references_ris"}
        nodes = [
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name in wanted
        ]
        namespace = {"re": re}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(source), "exec"), namespace)
        cls.export_ris = staticmethod(namespace["_format_references_ris"])

    def test_exports_doi_pmid_and_url_records(self):
        entries = chr(10).join([
            "Smith AB; 2024; Brain networks; Journal One; https://doi.org/10.1000/ABC",
            "Jones CD; 2022; Memory systems; Journal Two; PMID:12345",
            "Lee EF; 2021; Attention study; Journal Three; https://example.org/article",
        ])
        result, error = self.export_ris(entries)
        self.assertEqual(error, "")
        self.assertEqual(result.count("TY  - JOUR"), 3)
        self.assertIn("DO  - 10.1000/abc", result)
        self.assertIn("AN  - 12345", result)
        self.assertIn("UR  - https://example.org/article", result)
        self.assertTrue(result.endswith("ER  - " + chr(10)))

    def test_writes_each_author_as_separate_ris_tag(self):
        result, error = self.export_ris(
            "Smith AB and Jones CD | Lee EF; 2024; Brain networks; Journal; 10.1000/test"
        )
        self.assertEqual(error, "")
        self.assertIn(chr(10).join(["AU  - Smith AB", "AU  - Jones CD", "AU  - Lee EF"]), result)

    def test_rejects_incomplete_reference(self):
        result, error = self.export_ris("Smith AB; 2024; Missing fields")
        self.assertEqual(result, "")
        self.assertIn("five non-empty fields", error)

    def test_empty_register_returns_helpful_message(self):
        result, error = self.export_ris("")
        self.assertEqual(result, "")
        self.assertIn("Add structured reference records", error)


if __name__ == "__main__":
    unittest.main()
