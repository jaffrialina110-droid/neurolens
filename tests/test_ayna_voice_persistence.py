"""Regression checks for Ayna voice-chat persistence and upload limits."""

import ast
import unittest
from pathlib import Path


class AynaVoicePersistenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        cls.source = app_path.read_text(encoding="utf-8")
        tree = ast.parse(cls.source)
        cls.page = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "page_ayna_ai"
        )

    def test_voice_chat_creates_or_reuses_owner_scoped_conversation(self):
        calls = [
            node for node in ast.walk(self.page)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in (
                "ayna_create_conversation",
                "ayna_save_message",
            )
        ]
        names = [node.func.id for node in calls]
        self.assertIn("ayna_create_conversation", names)
        self.assertGreaterEqual(names.count("ayna_save_message"), 2)

    def test_voice_chat_persists_both_user_and_assistant_turns(self):
        self.assertIn(
            '"role": "user",\n                            "content": spoken_question',
            self.source,
        )
        self.assertIn(
            '"role": "assistant",\n                            "content": answer',
            self.source,
        )
        self.assertIn(
            'conversation_id,\n                                "user",\n                                spoken_question',
            self.source,
        )
        self.assertIn(
            'conversation_id,\n                                "assistant",\n                                answer',
            self.source,
        )

    def test_voice_input_is_transcribed_before_answer_generation(self):
        transcription_at = self.source.index(
            "transcription = client.models.generate_content("
        )
        answer_at = self.source.index(
            "answer = ayna_generate_response(",
            transcription_at,
        )
        self.assertLess(transcription_at, answer_at)
        self.assertIn("Return only the words spoken by the user.", self.source)

    def test_voice_transcription_reserves_daily_quota_before_gemini_call(self):
        page_source = ast.get_source_segment(self.source, self.page)
        reserve_at = page_source.index("voice_quota_reserved = ayna_reserve_daily_request(")
        transcription_at = page_source.index(
            "transcription = client.models.generate_content("
        )
        self.assertLess(reserve_at, transcription_at)
        self.assertIn("quota_reserved=True", page_source)
        self.assertIn("ayna_release_daily_request(user_id)", page_source)

    def test_voice_upload_and_transcript_lengths_are_bounded(self):
        self.assertIn("10 * 1024 * 1024", self.source)
        self.assertIn("len(spoken_question) > 4000", self.source)


if __name__ == "__main__":
    unittest.main()
