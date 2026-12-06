"""Static integration contracts for NeuroLens language and voice behavior.

These tests verify source wiring, not browser microphone or speech-synthesis
runtime behavior. Full interface localization remains an incremental task.
"""

import ast
import unittest
from pathlib import Path

from modules.language_preferences import SUPPORTED_LANGUAGES


ROOT = Path(__file__).resolve().parents[1]
APP_SOURCE = (ROOT / "app.py").read_text(encoding="utf-8")
APP_TREE = ast.parse(APP_SOURCE, filename="app.py")


def function_source(name):
    for node in APP_TREE.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return ast.get_source_segment(APP_SOURCE, node)
    raise AssertionError(f"Function not found: {name}")


class LanguageVoiceIntegrationContractTests(unittest.TestCase):
    def test_exactly_two_language_choices_are_configured(self):
        self.assertEqual(SUPPORTED_LANGUAGES, ("Roman English", "English"))
        self.assertIn("options=SUPPORTED_LANGUAGES", APP_SOURCE)

    def test_signed_in_language_is_loaded_from_account_storage(self):
        source = function_source("ayna_active_language")
        self.assertIn('st.session_state.get("authenticated") is True', source)
        self.assertIn("get_language_preference(user_id, get_local_db)", source)
        self.assertIn('st.session_state.get("neurolens_language_guest", "English")', source)

    def test_ai_prompt_explicitly_follows_selected_language(self):
        source = function_source("ayna_system_prompt")
        self.assertIn("ayna_active_language()", source)
        self.assertIn("Roman English (Roman Urdu/Hindi style", source)
        self.assertIn("Write all user-facing text in English.", source)

    def test_voice_input_uses_language_specific_transcription_instruction(self):
        source = function_source("page_ayna_ai")
        self.assertIn("st.audio_input(", source)
        self.assertIn("ayna_system_prompt(language)", source)
        self.assertIn("Transcribe the spoken question and answer", source)
        self.assertIn('if language == "Roman English"', source)
        self.assertIn("else", source)

    def test_voice_output_uses_language_specific_speech_locale(self):
        source = function_source("ayna_speak_button")
        self.assertIn('"en-PK" if language == "Roman English" else "en-US"', source)
        self.assertIn("SpeechSynthesisUtterance", source)
        self.assertIn("window.speechSynthesis.speak(speech)", source)

    def test_voice_output_escapes_user_or_ai_text_before_script_embedding(self):
        source = function_source("ayna_speak_button")
        for escaped in ('replace("&", "\\\\u0026")',
                        'replace("<", "\\\\u003c")',
                        'replace(">", "\\\\u003e")'):
            self.assertIn(escaped, source)


if __name__ == "__main__":
    unittest.main()
