"""Regression tests for DOI and PMID bibliography link display."""

import ast
import re
import unittest
from pathlib import Path


class BibliographyIdentifierDisplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(source.read_text(encoding="utf-8"))
        wanted = {"_normalise_reference_identifier", "_display_reference_identifier"}
        nodes = [
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name in wanted
        ]
        namespace = {"re": re}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(source), "exec"), namespace)
        cls.display = staticmethod(namespace["_display_reference_identifier"])

    def test_doi_is_rendered_as_canonical_resolver_link(self):
        self.assertEqual(
            self.display("DOI: 10.1000/ABC"),
            "https://doi.org/10.1000/abc",
        )

    def test_pmid_is_rendered_as_pubmed_link(self):
        self.assertEqual(
            self.display("PMID: 12345"),
            "https://pubmed.ncbi.nlm.nih.gov/12345/",
        )

    def test_other_urls_are_preserved(self):
        self.assertEqual(
            self.display("https://example.org/article"),
            "https://example.org/article",
        )


if __name__ == "__main__":
    unittest.main()
