import unittest

from modules.ebook_metadata import (
    EbookMetadataError,
    decrypt_ebook_metadata,
    encrypt_ebook_metadata,
)


class EbookMetadataTests(unittest.TestCase):
    @staticmethod
    def encrypt(value):
        return "cipher:" + value[::-1]

    @staticmethod
    def decrypt(value):
        if not value.startswith("cipher:"):
            raise ValueError("bad ciphertext")
        return value[len("cipher:"):][::-1]

    def test_encrypts_title_and_category_without_returning_plaintext(self):
        result = encrypt_ebook_metadata(
            "Private Chapter", "Personal Writing", self.encrypt
        )
        self.assertEqual(set(result), {"encrypted_title", "encrypted_category"})
        self.assertNotIn("Private Chapter", repr(result))
        self.assertNotIn("Personal Writing", repr(result))
        self.assertEqual(
            decrypt_ebook_metadata(result, self.decrypt),
            {"title": "Private Chapter", "category": "Personal Writing"},
        )

    def test_decryption_fails_closed_for_missing_metadata(self):
        for row in ({}, {"encrypted_title": "cipher:x"},
                    {"encrypted_title": "", "encrypted_category": "cipher:y"}):
            with self.subTest(row=row):
                with self.assertRaises(EbookMetadataError):
                    decrypt_ebook_metadata(row, self.decrypt)

    def test_wrong_key_or_corrupt_ciphertext_fails_closed(self):
        row = encrypt_ebook_metadata("Title", "Category", self.encrypt)
        with self.assertRaises(EbookMetadataError):
            decrypt_ebook_metadata(row, lambda value: (_ for _ in ()).throw(ValueError("wrong key")))

    def test_invalid_inputs_are_rejected(self):
        for title, category in (("", "Category"), ("  ", "Category"),
                                ("Title", ""), ("Title", "  "),
                                (None, "Category"), ("Title", None)):
            with self.subTest(title=title, category=category):
                with self.assertRaises(EbookMetadataError):
                    encrypt_ebook_metadata(title, category, self.encrypt)

    def test_invalid_encryptor_output_is_rejected(self):
        with self.assertRaises(EbookMetadataError):
            encrypt_ebook_metadata("Title", "Category", lambda value: "")

    def test_non_mapping_rows_are_rejected(self):
        with self.assertRaises(EbookMetadataError):
            decrypt_ebook_metadata(None, self.decrypt)


if __name__ == "__main__":
    unittest.main()
