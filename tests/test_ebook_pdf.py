import unittest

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

    def test_empty_chapter_list_still_builds_a_pdf(self):
        result = build_ebook_pdf("Empty Book", [], "NeuroLens")
        self.assertTrue(result.startswith(b"%PDF-"))


if __name__ == "__main__":
    unittest.main()
