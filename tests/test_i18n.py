"""Tests for safe, incremental NeuroLens UI translations."""
import unittest

from modules.i18n import ROMAN_ENGLISH, translate_text
from modules.language_preferences import SUPPORTED_LANGUAGES


class InterfaceTranslationTests(unittest.TestCase):
    def test_supported_languages_are_exactly_the_two_requested_choices(self):
        self.assertEqual(SUPPORTED_LANGUAGES, ("Roman English", "English"))

    def test_navigation_labels_have_roman_english_translations(self):
        navigation = (
            "Welcome", "Staging Feature Status", "Account", "Lab",
            "Cognitive Challenges", "CSTC Circuit Learning", "Explore Brain",
            "Personal Healing", "Private Journal", "Research Library",
            "Personal eBook", "Photo Studio", "Progress Dashboard", "Ayna AI",
            "Appointments", "Owner Control Center", "Staff Workspace",
            "Advanced Stage",
        )
        for label in navigation:
            with self.subTest(label=label):
                self.assertIn(label, ROMAN_ENGLISH)
                self.assertTrue(translate_text(label, "Roman English"))

    def test_english_is_returned_unchanged(self):
        self.assertEqual(translate_text("Welcome", "English"), "Welcome")

    def test_unknown_scientific_or_user_text_falls_back_unchanged(self):
        value = "Cortico-striato-thalamo-cortical loop"
        self.assertEqual(translate_text(value, "Roman English"), value)

    def test_invalid_language_and_non_text_values_fail_safely(self):
        self.assertEqual(translate_text("Welcome", "Urdu"), "Welcome")
        self.assertIsNone(translate_text(None, "Roman English"))


if __name__ == "__main__":
    unittest.main()
