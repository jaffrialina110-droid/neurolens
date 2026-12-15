"""Runtime tests for pure cognitive progress data helpers."""

import math
import unittest

from modules.cognitive_progress import (
    normalize_cognitive_score,
    normalize_response_time_ms,
)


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


class ResponseTimeNormalizationTests(unittest.TestCase):
    def test_accepts_zero_positive_and_numeric_strings(self):
        self.assertEqual(normalize_response_time_ms(0), 0.0)
        self.assertEqual(normalize_response_time_ms(125), 125.0)
        self.assertEqual(normalize_response_time_ms("42.5"), 42.5)

    def test_rejects_missing_boolean_negative_and_non_numeric_values(self):
        for value in (None, True, False, -0.1, "not-a-time", object()):
            with self.subTest(value=repr(value)):
                self.assertIsNone(normalize_response_time_ms(value))

    def test_rejects_non_finite_and_overflowing_values(self):
        for value in (math.nan, math.inf, -math.inf, "NaN", "Infinity", "-Infinity", "1e10000"):
            with self.subTest(value=repr(value)):
                self.assertIsNone(normalize_response_time_ms(value))


if __name__ == "__main__":
    unittest.main()
