"""Regression tests for Adaptive Cognitive Exercise answer validation."""

import ast
import unittest
from pathlib import Path
from types import SimpleNamespace


class AdaptiveExerciseAnswerValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = Path(__file__).resolve().parents[1] / "modules" / "exercises.py"
        tree = ast.parse(source.read_text(encoding="utf-8"))
        cls.functions = {
            node.name: node for node in tree.body
            if isinstance(node, ast.FunctionDef)
        }
        module = ast.Module(
            body=[
                cls.functions["_is_valid_answer"],
                cls.functions["_submit_answer"],
            ],
            type_ignores=[],
        )
        ast.fix_missing_locations(module)
        cls.namespace = {
            "st": SimpleNamespace(session_state={}),
            "LEVELS": {
                1: {"questions": 5},
                2: {"questions": 6},
                3: {"questions": 7},
                4: {"questions": 8},
            },
        }
        exec(compile(module, str(source), "exec"), cls.namespace)

    def test_only_an_offered_option_is_accepted(self):
        valid = self.namespace["_is_valid_answer"]
        question = {"items": ["A", "B"], "answer": "B"}
        self.assertTrue(valid(question, "A"))
        self.assertTrue(valid(question, "B"))
        self.assertFalse(valid(question, "C"))

    def test_malformed_question_is_rejected(self):
        valid = self.namespace["_is_valid_answer"]
        self.assertFalse(valid(None, "A"))
        self.assertFalse(valid({"items": "AB", "answer": "A"}, "A"))
        self.assertFalse(valid({"items": [], "answer": "A"}, "A"))
        self.assertFalse(valid({"items": ["A"], "answer": "B"}, "A"))

    def test_invalid_answer_does_not_change_session_counters(self):
        state = SimpleNamespace(
            exercise_current={"items": ["A", "B"], "answer": "B"},
            exercise_total=2,
            exercise_correct=1,
            exercise_score=100,
            exercise_level=1,
            exercise_started=True,
        )
        state.get = lambda key, default=None: getattr(state, key, default)
        self.namespace["st"].session_state = state
        self.namespace["_submit_answer"]("not-an-option")
        self.assertEqual(state.exercise_total, 2)
        self.assertEqual(state.exercise_correct, 1)
        self.assertEqual(state.exercise_score, 100)


    def test_stale_answer_after_session_end_is_ignored(self):
        state = SimpleNamespace(
            exercise_current={"items": ["A", "B"], "answer": "B"},
            exercise_total=5,
            exercise_correct=3,
            exercise_score=300,
            exercise_level=1,
            exercise_started=False,
        )
        state.get = lambda key, default=None: getattr(state, key, default)
        self.namespace["st"].session_state = state
        self.namespace["_submit_answer"]("B")
        self.assertEqual(state.exercise_total, 5)
        self.assertEqual(state.exercise_correct, 3)
        self.assertEqual(state.exercise_score, 300)


if __name__ == "__main__":
    unittest.main()
