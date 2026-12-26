"""Tests for safe speech-text encoding in the Brain Journey module."""

import json
import unittest

from modules.brain_journey import _javascript_string_literal


class BrainJourneyVoiceEncodingTests(unittest.TestCase):
    def test_encodes_text_as_a_quoted_javascript_string(self):
        source = 'Backtick ` and interpolation ${alert("x")}\nsecond line'
        encoded = _javascript_string_literal(source)
        self.assertEqual(json.loads(encoded), source)
        self.assertTrue(encoded.startswith('"'))
        self.assertTrue(encoded.endswith('"'))

    def test_handles_quotes_backslashes_and_unicode(self):
        source = 'Ayna says: "hello" \\ 🧠'
        self.assertEqual(
            json.loads(_javascript_string_literal(source)),
            source,
        )


if __name__ == "__main__":
    unittest.main()
