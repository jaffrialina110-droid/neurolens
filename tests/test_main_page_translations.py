"""Regression checks for Roman English coverage in primary app pages."""
import unittest
from pathlib import Path

from modules.i18n import translate_text


SOURCE = (Path(__file__).resolve().parents[1] / "app.py").read_text(
    encoding="utf-8"
)


class MainPageTranslationTests(unittest.TestCase):
    def test_welcome_page_uses_selected_language_for_hero_and_features(self):
        self.assertIn("def page_welcome():\n    language = ayna_active_language()", SOURCE)
        self.assertIn(
            'translate_text("Welcome to NeuroLens", language)', SOURCE
        )
        self.assertIn(
            "translate_text(item[1], language)", SOURCE
        )
        self.assertIn(
            "translate_text(step, language)", SOURCE
        )

    def test_welcome_hero_interpolates_escaped_translation_values(self):
        self.assertIn(
            "    st.markdown(" + chr(10)
            + '        f"""' + chr(10)
            + '        <div class="neuro-hero">',
            SOURCE,
        )
        self.assertIn(
            '{html.escape(translate_text("Welcome to NeuroLens", language))}',
            SOURCE,
        )

    def test_main_page_titles_use_selected_language(self):
        titles = (
            "Your NeuroLens Account",
            "Interactive Brain Explorer",
            "CSTC Circuit Learning",
            "Interactive Neuroscience Lab",
            "Cognitive Challenges",
            "Private Journal",
            "Personal Healing Journey",
            "NeuroLens Research Library",
            "Personal eBook Studio",
            "📊 My Progress",
            "📅 Appointments & Consultation",
        )
        for title in titles:
            with self.subTest(title=title):
                language_expression = (
                    "language" if title == "Your NeuroLens Account"
                    else "ayna_active_language()"
                )
                self.assertIn(
                    f'st.title(translate_text("{title}", {language_expression}))',
                    SOURCE,
                )
                self.assertIsInstance(
                    translate_text(title, "Roman English"), str
                )

    def test_account_controls_and_status_labels_use_selected_language(self):
        for label in (
            "Current password",
            "New password",
            "Confirm new password",
            "Update password",
            "Username or email",
            "Create your account",
        ):
            with self.subTest(label=label):
                self.assertIn(
                    f'translate_text("{label}", language)', SOURCE
                )

    def test_shared_brand_header_and_footer_translate_tagline(self):
        self.assertIn(
            "translate_text(TAGLINE, language)", SOURCE
        )
        self.assertIn(
            "translate_text(TAGLINE, ayna_active_language())", SOURCE
        )

    def test_unknown_page_copy_is_preserved_until_reviewed(self):
        technical_copy = "Cortico-striato-thalamo-cortical circuit"
        self.assertEqual(
            translate_text(technical_copy, "Roman English"), technical_copy
        )


if __name__ == "__main__":
    unittest.main()
