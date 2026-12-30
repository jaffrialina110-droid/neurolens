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
        wanted = {"_normalise_reference_identifier", "_format_references_ris", "_format_reference_library_ris"}
        nodes = [
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name in wanted
        ]
        namespace = {"re": re}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(source), "exec"), namespace)
        cls.export_ris = staticmethod(namespace["_format_references_ris"])
        cls.export_library_ris = staticmethod(namespace["_format_reference_library_ris"])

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


    def test_structured_library_export_preserves_source_types(self):
        records = [
            {"source_type": "Journal article", "title": "Article", "authors": "Smith AB; Jones CD", "year": "2024", "journal_publisher": "Journal A"},
            {"source_type": "Book", "title": "Book", "authors": "Lee EF", "year": "2020", "journal_publisher": "Publisher B"},
            {"source_type": "Book chapter", "title": "Chapter", "year": "2021", "journal_publisher": "Edited Book"},
            {"source_type": "Conference paper", "title": "Proceedings paper", "year": "2022", "journal_publisher": "Conference C"},
            {"source_type": "Report", "title": "Report", "year": "2023", "journal_publisher": "Institute D"},
            {"source_type": "Webpage", "title": "Web page", "url": "https://example.org"},
            {"source_type": "Thesis / dissertation", "title": "Thesis"},
            {"source_type": "Other", "title": "Other source"},
        ]
        result, error = self.export_library_ris(records)
        self.assertEqual(error, "")
        for ris_type in ("JOUR", "BOOK", "CHAP", "CPAPER", "RPRT", "ELEC", "THES", "GEN"):
            self.assertIn("TY  - " + ris_type, result)
        self.assertIn("AU  - Smith AB" + chr(10) + "AU  - Jones CD", result)
        self.assertIn("JO  - Journal A", result)
        self.assertIn("PB  - Publisher B", result)
        self.assertIn("T2  - Edited Book", result)

    def test_book_chapter_and_conference_export_extra_metadata(self):
        records = [
            {
                "source_type": "Book chapter",
                "title": "Cognitive control",
                "authors": "Smith AB",
                "year": "2024",
                "journal_publisher": "Academic Press",
                "editor": "Jones CD",
                "container_title": "Handbook of Cognition",
                "publisher_place": "London",
                "edition": "2",
                "isbn_issn": "978-1-23456-789-0; 1234-5678",
                "pages": "20-35",
            },
            {
                "source_type": "Conference paper",
                "title": "Neural systems",
                "year": "2025",
                "conference_name": "Annual Neuroscience Meeting",
                "container_title": "Proceedings Volume 4",
            },
        ]
        result, error = self.export_library_ris(records)
        self.assertEqual(error, "")
        self.assertIn("A2  - Jones CD", result)
        self.assertIn("T2  - Handbook of Cognition", result)
        self.assertIn("CY  - London", result)
        self.assertIn("ET  - 2", result)
        self.assertIn("SN  - 978-1-23456-789-0", result)
        self.assertIn("SN  - 1234-5678", result)
        self.assertIn("SP  - 20", result)
        self.assertIn("EP  - 35", result)
        self.assertIn("T2  - Annual Neuroscience Meeting", result)
        self.assertIn("T2  - Proceedings Volume 4", result)

    def test_structured_library_export_splits_common_author_separators(self):
        records = [{
            "source_type": "Journal article",
            "title": "Team study",
            "authors": "Smith, A. B. and Jones, C. D. & Lee, E. F. | Khan, G. H.",
            "year": "2025",
            "journal_publisher": "Journal X",
        }]
        result, error = self.export_library_ris(records)
        self.assertEqual(error, "")
        self.assertIn(
            chr(10).join([
                "AU  - Smith, A. B.",
                "AU  - Jones, C. D.",
                "AU  - Lee, E. F.",
                "AU  - Khan, G. H.",
            ]),
            result,
        )

    def test_structured_library_export_splits_multiple_editors_and_page_dash_variants(self):
        records = [
            {
                "source_type": "Book chapter",
                "title": "Learning and memory",
                "editor": "Jones, C.; Lee, E. and Khan, F.",
                "pages": "41–58",
            },
            {
                "source_type": "Book chapter",
                "title": "Attention",
                "editor": "Smith, A. & Brown, B.",
                "pages": "73—89",
            },
        ]
        result, error = self.export_library_ris(records)
        self.assertEqual(error, "")
        for editor in ("Jones, C.", "Lee, E.", "Khan, F.", "Smith, A.", "Brown, B."):
            self.assertIn("A2  - " + editor, result)
        self.assertIn("SP  - 41" + chr(10) + "EP  - 58", result)
        self.assertIn("SP  - 73" + chr(10) + "EP  - 89", result)

    def test_structured_library_export_accepts_serial_identifier_separators(self):
        records = [{
            "source_type": "Book",
            "title": "Research methods",
            "isbn_issn": "978-0-00-000000-1 | 2049-3630 and 1476-4687 & 0028-0836",
        }]
        result, error = self.export_library_ris(records)
        self.assertEqual(error, "")
        for identifier in (
            "978-0-00-000000-1", "2049-3630", "1476-4687", "0028-0836",
        ):
            self.assertIn("SN  - " + identifier, result)
        self.assertEqual(result.count("SN  - "), 4)

    def test_structured_library_export_keeps_single_serial_identifier_as_one_tag(self):
        records = [{
            "source_type": "Journal article",
            "title": "Attention and learning",
            "isbn_issn": "2049-3630",
        }]
        result, error = self.export_library_ris(records)
        self.assertEqual(error, "")
        self.assertEqual(result.count("SN  - "), 1)
        self.assertIn("SN  - 2049-3630", result)

    def test_structured_library_export_normalises_newlines_in_serial_identifiers(self):
        records = [{
            "source_type": "Book",
            "title": "Research methods",
            "isbn_issn": "978-0-00-000000-1" + chr(10) + "TY  - JOUR",
        }]
        result, error = self.export_library_ris(records)
        self.assertEqual(error, "")
        self.assertEqual(result.count("TY  - "), 1)
        self.assertIn("SN  - 978-0-00-000000-1 TY - JOUR", result)

    def test_structured_library_export_deduplicates_repeated_serial_identifiers(self):
        records = [{
            "source_type": "Book",
            "title": "Research methods",
            "isbn_issn": "978-0-00-000000-1; 2049-3630; 978-0-00-000000-1",
        }]
        result, error = self.export_library_ris(records)
        self.assertEqual(error, "")
        self.assertEqual(result.count("SN  - "), 2)
        self.assertEqual(result.count("SN  - 978-0-00-000000-1"), 1)

    def test_structured_library_export_sanitizes_newlines_across_metadata(self):
        newline = chr(10)
        records = [{
            "source_type": "Book",
            "title": "Research methods" + newline + "TY  - JOUR",
            "doi": "10.1234/example" + newline + "ER  - ",
            "url": "https://example.org/page" + newline + "TY  - JOUR",
            "access_date": "2026-12-30" + newline + "ER  - ",
        }]
        result, error = self.export_library_ris(records)
        self.assertEqual(error, "")
        self.assertEqual(result.count("TY  - "), 1)
        self.assertEqual(result.count("ER  - "), 1)
        self.assertIn("TI  - Research methods TY - JOUR", result)
        self.assertIn("DO  - 10.1234/example ER -", result)
        self.assertIn("UR  - https://example.org/page TY - JOUR", result)

    def test_structured_library_export_deduplicates_serial_identifiers_case_insensitively(self):
        records = [{
            "source_type": "Book",
            "title": "Neuroscience",
            "isbn_issn": "ABC-123; abc-123; 978-0-00-000000-1",
        }]
        result, error = self.export_library_ris(records)
        self.assertEqual(error, "")
        self.assertEqual(result.count("SN  - "), 2)
        self.assertIn("SN  - ABC-123", result)

    def test_structured_library_export_normalises_doi_prefixes(self):
        records = [
            {"source_type": "Journal article", "title": "Resolver URL", "doi": "https://doi.org/10.1234/ABC"},
            {"source_type": "Journal article", "title": "WWW resolver URL", "doi": "http://www.doi.org/10.1234/DEF"},
            {"source_type": "Journal article", "title": "DOI label", "doi": "doi: 10.1234/GHI"},
        ]
        result, error = self.export_library_ris(records)
        self.assertEqual(error, "")
        for identifier in ("10.1234/ABC", "10.1234/DEF", "10.1234/GHI"):
            self.assertIn("DO  - " + identifier, result)
        self.assertNotIn("doi.org/", result)
        self.assertNotIn("doi: ", result)

    def test_structured_library_export_omits_blank_access_date(self):
        records = [{
            "source_type": "Book",
            "title": "Neuroscience",
            "access_date": "   " + chr(9) + "  ",
        }]
        result, error = self.export_library_ris(records)
        self.assertEqual(error, "")
        self.assertNotIn("Y2  -", result)
        self.assertIn("ER  -", result)

    def test_structured_library_export_removes_control_characters(self):
        records = [{
            "source_type": "Book",
            "title": "Neuro" + chr(0) + "science",
            "doi": "10.1234/" + chr(7) + "example",
        }]
        result, error = self.export_library_ris(records)
        self.assertEqual(error, "")
        self.assertIn("TI  - Neuro science", result)
        self.assertIn("DO  - 10.1234/ example", result)

    def test_structured_library_export_handles_empty_records(self):
        result, error = self.export_library_ris([])
        self.assertEqual(result, "")
        self.assertIn("empty", error.lower())

if __name__ == "__main__":
    unittest.main()
