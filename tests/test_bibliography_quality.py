"""Regression tests for bibliography quality checks."""

import ast
import re
import unittest
from pathlib import Path


class BibliographyQualityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(source.read_text(encoding="utf-8"))
        wanted = {"_normalise_reference_identifier", "_audit_reference_quality"}
        nodes = [
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name in wanted
        ]
        namespace = {"re": re}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(source), "exec"), namespace)
        cls.audit = staticmethod(namespace["_audit_reference_quality"])

    def test_same_title_with_different_identifiers_is_flagged(self):
        entries = "\n".join([
            "A Author; 2022; Neural mechanisms of attention; Journal A; 10.1000/one",
            "B Author; 2023; neural mechanisms of attention!; Journal B; https://example.org/paper",
        ])
        report, duplicate_ids, missing_ids = self.audit(entries)
        self.assertIn("Possible duplicate-title line pairs (manual review required): 1/2", report)
        self.assertEqual(duplicate_ids, [])
        self.assertEqual(missing_ids, [2])

    def test_different_titles_are_not_flagged_as_title_duplicates(self):
        entries = "\n".join([
            "A Author; 2022; Attention and memory; Journal A; 10.1000/one",
            "B Author; 2023; Memory and attention; Journal B; 10.1000/two",
        ])
        report, _, _ = self.audit(entries)
        self.assertIn("Possible duplicate-title line pairs (manual review required): None", report)

    def test_duplicate_identifier_and_title_can_both_be_reported(self):
        entries = "\n".join([
            "A Author; 2022; Brain networks; Journal A; https://doi.org/10.1000/abc",
            "B Author; 2022; brain networks; Journal A; DOI: 10.1000/abc",
        ])
        report, duplicate_ids, _ = self.audit(entries)
        self.assertEqual(duplicate_ids, [(1, 2)])
        self.assertIn("Possible duplicate-title line pairs (manual review required): 1/2", report)


if __name__ == "__main__":
    unittest.main()
