"""Runtime tests for pure cognitive progress data helpers."""

import math
import unittest

from modules.cognitive_progress import (
    normalize_cognitive_score,
    normalize_response_time_ms,
    normalize_cognitive_rounds,
    parse_cognitive_details,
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



class CognitiveRoundNormalizationTests(unittest.TestCase):
    def test_normalizes_valid_round_rows(self):
        self.assertEqual(
            normalize_cognitive_rounds([
                {"round": 1, "accuracy_percent": "87.5", "response_time_ms": 420},
                {"round": "2", "accuracy_percent": 100, "response_time_ms": "0"},
            ]),
            [
                {"round": 1, "accuracy_percent": 87.5, "response_time_ms": 420.0},
                {"round": 2, "accuracy_percent": 100.0, "response_time_ms": 0.0},
            ],
        )

    def test_skips_malformed_and_empty_round_rows(self):
        self.assertEqual(
            normalize_cognitive_rounds([
                None,
                "invalid",
                {},
                {"round": True, "accuracy_percent": "NaN", "response_time_ms": -1},
            ]),
            [],
        )

    def test_invalid_fields_are_cleared_without_losing_valid_round(self):
        self.assertEqual(
            normalize_cognitive_rounds([
                {"round": 3, "accuracy_percent": 120, "response_time_ms": float("inf")},
                {"round": 0, "accuracy_percent": 55, "response_time_ms": "bad"},
            ]),
            [
                {"round": 3, "accuracy_percent": None, "response_time_ms": None},
                {"round": None, "accuracy_percent": 55.0, "response_time_ms": None},
            ],
        )

    def test_non_list_history_is_empty(self):
        for value in (None, {}, "[]", 42):
            with self.subTest(value=repr(value)):
                self.assertEqual(normalize_cognitive_rounds(value), [])


class CognitiveDetailsParsingTests(unittest.TestCase):
    def test_accepts_dictionary_and_returns_a_copy(self):
        original = {"result_type": "task_performance", "score": 90}
        parsed = parse_cognitive_details(original)
        self.assertEqual(parsed, original)
        self.assertIsNot(parsed, original)

    def test_parses_serialized_dictionary(self):
        self.assertEqual(
            parse_cognitive_details('{"result_type":"task_performance","round_count":3}'),
            {"result_type": "task_performance", "round_count": 3},
        )

    def test_rejects_invalid_json_and_non_dictionary_json(self):
        for value in ("{invalid", "[]", "null", "42", '"text"'):
            with self.subTest(value=value):
                self.assertEqual(parse_cognitive_details(value), {})

    def test_rejects_non_string_non_dictionary_values(self):
        for value in (None, 42, 3.14, True, [], object()):
            with self.subTest(value=repr(value)):
                self.assertEqual(parse_cognitive_details(value), {})


if __name__ == "__main__":
    unittest.main()
