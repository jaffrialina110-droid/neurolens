import unittest
from unittest.mock import patch

from modules.ebook_pdf import build_ebook_pdf


class EbookPdfTests(unittest.TestCase):
    def test_builds_a_pdf_for_normal_content(self):
        result = build_ebook_pdf(
            "NeuroLens Notes",
            [{"title": "Chapter One", "content": "First line\nSecond line"}],
            "Ayna",
        )
        self.assertTrue(result.startswith(b"%PDF-"))
        self.assertGreater(len(result), 500)

    def test_escapes_markup_in_title_author_and_chapter_content(self):
        result = build_ebook_pdf(
            "<script>Title & Notes</script>",
            [{
                "title": "<b>Chapter & One</b>",
                "content": "<script>alert(1)</script> & plain text",
            }],
            "<img src=x onerror=alert(1)>",
        )
        self.assertTrue(result.startswith(b"%PDF-"))
        self.assertGreater(len(result), 500)

    def test_user_text_is_escaped_before_reportlab_parses_it(self):
        with (
            patch("reportlab.platypus.Paragraph") as paragraph,
            patch("reportlab.platypus.SimpleDocTemplate"),
        ):
            build_ebook_pdf(
                "<script>Book</script>",
                [{"title": "<b>Chapter</b>", "content": "<script>Body</script>"}],
                "<img src=x>",
            )

        parsed_text = [call.args[0] for call in paragraph.call_args_list]
        combined_text = "\n".join(parsed_text)

        self.assertIn("&lt;script&gt;Book&lt;/script&gt;", combined_text)
        self.assertIn("&lt;b&gt;Chapter&lt;/b&gt;", combined_text)
        self.assertIn("&lt;script&gt;Body&lt;/script&gt;", combined_text)
        self.assertIn("&lt;img src=x&gt;", combined_text)
        self.assertNotIn("<script>", combined_text)
        self.assertNotIn("<img", combined_text)

    def test_pdf_document_metadata_is_explicit_and_excludes_chapter_content(self):
        with patch("reportlab.platypus.SimpleDocTemplate") as document:
            build_ebook_pdf(
                "Private book title",
                [{"title": "Chapter", "content": "Private body text"}],
                "Ayna",
            )

        self.assertEqual(document.return_value.title, "Private book title")
        self.assertEqual(document.return_value.author, "Ayna")
        self.assertEqual(
            document.return_value.subject,
            "Personal eBook created in NeuroLens",
        )
        self.assertEqual(document.return_value.creator, "NeuroLens")
        self.assertNotIn("Private body text", document.return_value.subject)

    def test_empty_chapter_list_still_builds_a_pdf(self):
        result = build_ebook_pdf("Empty Book", [], "NeuroLens")
        self.assertTrue(result.startswith(b"%PDF-"))


    def test_rejects_non_string_title_or_author(self):
        for title, author in ((None, "Ayna"), ("Book", None), (123, "Ayna")):
            with self.subTest(title=title, author=author):
                with self.assertRaises(ValueError):
                    build_ebook_pdf(title, [], author)

    def test_rejects_malformed_chapters(self):
        for chapters in (
            "not-a-list",
            [None],
            [{"title": "Chapter", "content": 123}],
            [{"title": "x" * 501, "content": "Body"}],
            [{"title": "Chapter", "content": "x" * 500_001}],
        ):
            with self.subTest(chapters_type=type(chapters).__name__):
                with self.assertRaises(ValueError):
                    build_ebook_pdf("Book", chapters, "Ayna")

    def test_rejects_excessive_chapter_count_and_total_export_size(self):
        with self.assertRaises(ValueError):
            build_ebook_pdf("Book", [
                {"title": "Chapter", "content": "Body"} for _ in range(201)
            ], "Ayna")
        with self.assertRaises(ValueError):
            build_ebook_pdf("Book", [
                {"title": "Chapter", "content": "x" * 500_000}
                for _ in range(5)
            ], "Ayna")


if __name__ == "__main__":
    unittest.main()
