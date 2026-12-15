"""Runtime tests for pure cognitive progress data helpers."""

import math
import unittest

from modules.cognitive_progress import normalize_cognitive_score


class CognitiveScoreNormalizationTests(unittest.TestCase):
    def test_accepts_finite_numbers_and_numeric_strings(self):
        self.assertEqual(normalize_cognitive_score(82), 82.0)
        self.assertEqual(normalize_cognitive_score(0), 0.0)
        self.assertEqual(normalize_cognitive_score("73.5"), 73.5)

    def test_rejects_missing_boolean_and_non_numeric_values(self):
        for value in (None, True, False, "not-a-score", object()):
            with self.subTest(value=repr(value)):
                self.assertIsNone(normalize_cognitive_score(value))

    def test_rejects_non_finite_numbers(self):
        for value in (math.nan, math.inf, -math.inf, "NaN", "Infinity", "-Infinity"):
            with self.subTest(value=repr(value)):
                self.assertIsNone(normalize_cognitive_score(value))

    def test_rejects_overflowing_numeric_strings(self):
        self.assertIsNone(normalize_cognitive_score("1e10000"))


if __name__ == "__main__":
    unittest.main()
