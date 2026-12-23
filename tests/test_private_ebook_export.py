"""Tests for unlocked-session private eBook JSON serialization."""
import json
import unittest

from modules.private_ebook_export import build_private_ebook_export


class PrivateEbookExportTests(unittest.TestCase):
    def test_exports_only_allowlisted_decrypted_chapter_fields(self):
        chapters = [{
            "id": "chapter-1",
            "title": "My notes",
            "category": "Research Notes",
            "content": "Private writing",
            "created_at": "2026-12-18T10:00:00",
            "encrypted_content": "CIPHERTEXT",
            "master_key": "DO_NOT_EXPORT",
        }]
        result = json.loads(build_private_ebook_export("My Book", chapters))
        self.assertEqual(result["export_format"], "neurolens-private-ebook-v1")
        self.assertEqual(result["chapters"][0]["content"], "Private writing")
        self.assertNotIn("encrypted_content", result["chapters"][0])
        self.assertNotIn("master_key", result["chapters"][0])
        self.assertNotIn("CIPHERTEXT", json.dumps(result))
        self.assertNotIn("DO_NOT_EXPORT", json.dumps(result))
        self.assertIn("not encrypted", result["notice"])

    def test_empty_book_is_exportable(self):
        result = json.loads(build_private_ebook_export("Empty Book", []))
        self.assertEqual(result["chapters"], [])

    def test_invalid_book_title_or_chapter_rejected(self):
        with self.assertRaises(ValueError):
            build_private_ebook_export(" ", [])
        with self.assertRaises(ValueError):
            build_private_ebook_export("My Book", [{"id": "1"}])


if __name__ == "__main__":
    unittest.main()
