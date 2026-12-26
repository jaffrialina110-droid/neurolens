"""Regression tests for Voice Mood Analysis upload and speech-output safety."""

import json
import unittest

from modules.behaviour import (
    _analyse_voice,
    _javascript_string_literal,
)


class FakeUpload:
    def __init__(self, data, mime_type="audio/wav"):
        self.data = data
        self.type = mime_type

    def getvalue(self):
        return self.data


class BehaviourVoiceSecurityTests(unittest.TestCase):
    def test_invalid_audio_is_rejected_before_provider_processing(self):
        result = _analyse_voice(FakeUpload(b"not a WAV recording"))
        self.assertEqual(result["mood"], "Voice not analysed")
        self.assertIn("Audio AI provider ko send nahi ki gayi", result["message"])

    def test_safe_speech_literal_round_trips_quotes_and_unicode(self):
        source = 'Ayna ` ${alert("x")} </script> & 🧠\\nsecond line'
        encoded = _javascript_string_literal(source)
        self.assertEqual(json.loads(encoded), source)
        self.assertNotIn("</script>", encoded)
        self.assertIn("\\u003c", encoded)

    def test_safe_speech_literal_handles_apostrophes_and_backslashes(self):
        source = "Ayna\'s voice: \\\\ hello"
        self.assertEqual(json.loads(_javascript_string_literal(source)), source)


if __name__ == "__main__":
    unittest.main()
