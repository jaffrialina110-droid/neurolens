import ast
import re
import unittest
from pathlib import Path


def load_exporter():
    source = Path("app.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    node = next(
        item for item in tree.body
        if isinstance(item, ast.FunctionDef)
        and item.name == "_format_reference_library_ris"
    )
    module = ast.Module(body=[node], type_ignores=[])
    namespace = {"re": re}
    exec(compile(module, "app.py", "exec"), namespace)
    return namespace[node.name]


class ReferenceLibraryRISTypeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.export = staticmethod(load_exporter())

    def test_preserves_source_specific_ris_types(self):
        records = [
            {"source_type": "Journal article", "title": "Journal title"},
            {"source_type": "Book", "title": "Book title"},
            {"source_type": "Book chapter", "title": "Chapter title"},
            {"source_type": "Conference paper", "title": "Conference title"},
            {"source_type": "Report", "title": "Report title"},
            {"source_type": "Webpage", "title": "Web title"},
            {"source_type": "Thesis / dissertation", "title": "Thesis title"},
            {"source_type": "Other", "title": "Other title"},
        ]
        result, error = self.export(records)
        self.assertEqual(error, "")
        actual_types = [
            line for line in result.splitlines()
            if line.startswith("TY  - ")
        ]
        self.assertEqual(
            actual_types,
            [
                "TY  - JOUR", "TY  - BOOK", "TY  - CHAP", "TY  - CPAPER",
                "TY  - RPRT", "TY  - ELEC", "TY  - THES", "TY  - GEN",
            ],
        )

    def test_exports_common_metadata_and_doi(self):
        result, error = self.export([{
            "source_type": "Book chapter",
            "title": "Cognitive control",
            "authors": "Smith, A.; Jones, B.",
            "year": "2024",
            "journal_publisher": "Neuroscience Handbook",
            "volume": "2",
            "issue": "3",
            "pages": "20-35",
            "doi": "https://doi.org/10.1000/example",
            "url": "https://example.org/chapter",
            "access_date": "2026-12-30",
        }])
        self.assertEqual(error, "")
        for expected in (
            "TY  - CHAP", "AU  - Smith, A.", "AU  - Jones, B.",
            "PY  - 2024", "TI  - Cognitive control", "VL  - 2",
            "IS  - 3", "SP  - 20", "EP  - 35", "T2  - Neuroscience Handbook",
            "DO  - 10.1000/example", "UR  - https://example.org/chapter",
            "Y2  - 2026-12-30", "ER  - ",
        ):
            self.assertIn(expected, result)

    def test_source_type_matching_ignores_case_and_surrounding_whitespace(self):
        records = [
            {"source_type": "  jOuRnAl ArTiClE  ", "title": "Mixed case"},
            {"source_type": "BOOK CHAPTER", "title": "Upper case"},
            {"source_type": "Unknown source", "title": "Fallback"},
        ]
        result, error = self.export(records)
        self.assertEqual(error, "")
        actual_types = [
            line for line in result.splitlines()
            if line.startswith("TY  - ")
        ]
        self.assertEqual(actual_types, [
            "TY  - JOUR", "TY  - CHAP", "TY  - GEN",
        ])

    def test_empty_and_titleless_records_are_handled(self):
        self.assertEqual(self.export([])[1], "The reference library is empty.")
        self.assertEqual(
            self.export([{"source_type": "Book", "title": ""}])[1],
            "No references with titles were available to export.",
        )


    def test_doi_prefix_normalisation_is_case_insensitive_and_trims_punctuation(self):
        records = [
            {"title": "Uppercase resolver", "doi": "HTTPS://DOI.ORG/10.1234/ABC"},
            {"title": "Uppercase label", "doi": "DOI: 10.1234/DEF;"},
            {"title": "Bare DOI", "doi": "10.1234/GHI."},
        ]
        result, error = self.export(records)
        self.assertEqual(error, "")
        for identifier in ("10.1234/ABC", "10.1234/DEF", "10.1234/GHI"):
            self.assertIn("DO  - " + identifier, result)
        self.assertNotIn("doi.org/", result.lower())
        self.assertNotIn("doi: ", result.lower())


if __name__ == "__main__":
    unittest.main()
