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
        self.assertIn('"role": "user"', self.source)
        self.assertIn('"content": spoken_question', self.source)
        self.assertIn('"role": "assistant"', self.source)
        self.assertIn('"content": answer', self.source)
        self.assertIn('"user",', self.source)
        self.assertIn('"assistant",', self.source)
        self.assertIn('spoken_question,', self.source)
        self.assertIn('answer,', self.source)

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
        reserve_at = page_source.index("voice_quota_reservation_id = ayna_reserve_daily_request(")
        transcription_at = page_source.index(
            "transcription = client.models.generate_content("
        )
        self.assertLess(reserve_at, transcription_at)
        self.assertIn("quota_reservation_id=voice_quota_reservation_id", page_source)
        self.assertIn("ayna_release_daily_request(voice_quota_reservation_id)", page_source)


    def test_voice_quota_ownership_transfers_only_after_generator_returns(self):
        calls = [
            node for node in ast.walk(self.page)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "ayna_generate_response"
            and any(
                keyword.arg == "quota_reservation_id"
                and isinstance(keyword.value, ast.Name)
                and keyword.value.id == "voice_quota_reservation_id"
                for keyword in node.keywords
            )
        ]
        self.assertEqual(len(calls), 1)
        call = calls[0]
        assignment = next(
            node for node in ast.walk(self.page)
            if isinstance(node, ast.Assign)
            and any(
                isinstance(target, ast.Name)
                and target.id == "voice_quota_reservation_id"
                for target in node.targets
            )
            and isinstance(node.value, ast.Constant)
            and node.value.value is None
            and node.lineno > call.end_lineno
        )
        self.assertGreater(assignment.lineno, call.end_lineno)

    def test_voice_upload_and_transcript_lengths_are_bounded(self):
        audio_security = Path(__file__).resolve().parents[1] / "modules" / "audio_upload_security.py"
        audio_source = audio_security.read_text(encoding="utf-8")
        self.assertIn("10 * 1024 * 1024", audio_source)
        self.assertIn("is_valid_voice_recording", self.source)
        self.assertIn("len(spoken_question) > 4000", self.source)


    def test_voice_preflight_rejects_unconfigured_or_invalid_audio_before_quota(self):
        page_source = ast.get_source_segment(self.source, self.page)
        config_at = page_source.index("if genai is None or not GEMINI_API_KEY:")
        validation_at = page_source.index("elif not is_valid_voice_recording(voice_input):")
        reserve_at = page_source.index(
            "voice_quota_reservation_id = ayna_reserve_daily_request("
        )
        self.assertLess(config_at, validation_at)
        self.assertLess(validation_at, reserve_at)

    def test_voice_quota_is_released_for_unusable_transcripts_and_exceptions(self):
        page_source = ast.get_source_segment(self.source, self.page)
        self.assertIn("if not spoken_question:", page_source)
        self.assertIn("elif len(spoken_question) > 4000:", page_source)
        self.assertGreaterEqual(
            page_source.count("ayna_release_daily_request(voice_quota_reservation_id)"),
            3,
        )
        self.assertIn("except Exception:", page_source)

    def test_voice_generation_releases_reserved_quota_when_generation_fails(self):
        generation = next(
            node for node in ast.parse(self.source).body
            if isinstance(node, ast.FunctionDef)
            and node.name == "ayna_generate_response"
        )
        generation_source = ast.get_source_segment(self.source, generation)
        self.assertIn("if quota_reservation_id:", generation_source)
        self.assertIn("ayna_release_daily_request(reservation_id)", generation_source)
        self.assertIn("ayna_finalize_daily_request(reservation_id)", generation_source)


if __name__ == "__main__":
    unittest.main()
