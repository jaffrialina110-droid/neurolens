"""Regression checks for language-aware Ayna AI text and voice behavior."""
import unittest
from pathlib import Path

from modules.i18n import translate_text


SOURCE = (Path(__file__).resolve().parents[1] / "app.py").read_text(
    encoding="utf-8"
)


class AynaLanguageIntegrationTests(unittest.TestCase):
    def test_ai_prompt_resolves_account_or_guest_language(self):
        self.assertIn("def ayna_active_language():", SOURCE)
        self.assertIn(
            "return get_language_preference(user_id, get_local_db)", SOURCE
        )
        self.assertIn(
            'st.session_state.get("neurolens_language_guest", "English")',
            SOURCE,
        )

    def test_ai_system_prompt_explicitly_supports_both_languages(self):
        self.assertIn("def ayna_system_prompt(language=None):", SOURCE)
        self.assertIn("Write all user-facing text in Roman English", SOURCE)
        self.assertIn("Write all user-facing text in English", SOURCE)
        self.assertIn("{ayna_active_language()}", SOURCE)

    def test_voice_synthesis_uses_selected_language_tag(self):
        self.assertIn(
            'speech_language = "en-PK" if language == "Roman English" else "en-US"',
            SOURCE,
        )
        self.assertIn("speech.lang = {safe_language};", SOURCE)

    def test_voice_question_prompt_uses_selected_language(self):
        self.assertIn("ayna_system_prompt(language)", SOURCE)
        self.assertIn("Transcribe the spoken question and answer", SOURCE)
        self.assertIn("in Roman English (Latin script)", SOURCE)
        self.assertIn("in English.", SOURCE)

    def test_voice_requests_obey_the_ai_session_limit(self):
        self.assertIn(
            'limit = int(globals().get("AI_SESSION_LIMIT", 20))', SOURCE
        )
        self.assertIn(
            'st.session_state.get("ai_requests", 0) >= limit', SOURCE
        )

    def test_ai_controls_have_roman_english_translations(self):
        self.assertEqual(
            translate_text("Ask Ayna using your voice", "Roman English"),
            "Apni awaaz se Ayna se poochein",
        )
        self.assertEqual(
            translate_text("Record your question", "Roman English"),
            "Apna sawal record karein",
        )
        self.assertEqual(
            translate_text("Ask Ayna using your voice", "English"),
            "Ask Ayna using your voice",
        )


if __name__ == "__main__":
    unittest.main()
