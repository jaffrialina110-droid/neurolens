"""Regression tests for reference metadata consistency checks."""

import ast
import re
import unittest
from pathlib import Path


class ReferenceMetadataConsistencyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(source.read_text(encoding="utf-8"))
        node = next(
            item for item in tree.body
            if isinstance(item, ast.FunctionDef)
            and item.name == "_audit_reference_metadata_consistency"
        )
        namespace = {"re": re}
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(source), "exec"), namespace)
        cls.audit = staticmethod(namespace["_audit_reference_metadata_consistency"])

    def test_flags_mixed_author_separators_and_double_spaces(self):
        entries = "Smith, J. and Jones, A. & Lee, K.; 2024; Brain networks; Journal; 10.1000/a"
        report, author_lines, year_lines = self.audit(entries)
        self.assertEqual(author_lines, [1])
        self.assertEqual(year_lines, [])
        self.assertIn("Author-list formatting needs review", report)

    def test_flags_implausible_year_but_keeps_valid_year(self):
        entries = "\n".join([
            "Smith, J.; 1490; Old study; Journal; 10.1000/a",
            "Jones, A.; 2026; New study; Journal; 10.1000/b",
        ])
        _, author_lines, year_lines = self.audit(entries)
        self.assertEqual(author_lines, [])
        self.assertEqual(year_lines, [1])

    def test_clean_author_format_and_year_are_not_flagged(self):
        entries = "Smith, J. and Jones, A.; 2020; Brain study; 10.1000/a"
        _, author_lines, year_lines = self.audit(entries)
        # The six-field row is deliberately ignored rather than misparsed.
        self.assertEqual(author_lines, [])
        self.assertEqual(year_lines, [])


if __name__ == "__main__":
    unittest.main()
