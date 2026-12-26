"""Regression tests for Adaptive Cognitive Exercise answer deadlines."""

import ast
import unittest
from pathlib import Path
from types import SimpleNamespace


class SessionState(dict):
    __getattr__ = dict.__getitem__

    def __setattr__(self, key, value):
        self[key] = value


class AdaptiveExerciseDeadlineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = Path(__file__).resolve().parents[1] / "modules" / "exercises.py"
        tree = ast.parse(source.read_text(encoding="utf-8"))
        functions = {
            node.name: node for node in tree.body
            if isinstance(node, ast.FunctionDef)
        }
        module = ast.Module(
            body=[
                functions["_finish_session"],
                functions["_is_valid_answer"],
                functions["_expire_current_question"],
                functions["_submit_answer"],
            ],
            type_ignores=[],
        )
        ast.fix_missing_locations(module)
        cls.source = source
        cls.code = compile(module, str(source), "exec")

    def _namespace(self, state, clock):
        calls = []
        namespace = {
            "st": SimpleNamespace(session_state=state),
            "LEVELS": {
                1: {"time": 25, "questions": 5},
                2: {"time": 20, "questions": 6},
                3: {"time": 15, "questions": 7},
                4: {"time": 12, "questions": 8},
            },
            "time": SimpleNamespace(
                time=lambda: clock[0],
                strftime=lambda fmt: "2026-12-26 05:00",
            ),
            "_finish_session": lambda persist_result=None: calls.append("finished"),
            "_new_question": lambda: {"items": ["C", "D"], "answer": "D"},
        }
        exec(self.code, namespace)
        return namespace, calls

    def test_late_correct_answer_is_counted_as_timeout_not_scored(self):
        state = SessionState({
            "exercise_current": {"items": ["A", "B"], "answer": "B"},
            "exercise_level": 1,
            "exercise_total": 0,
            "exercise_correct": 0,
            "exercise_score": 0,
            "exercise_index": 0,
            "exercise_started": True,
            "exercise_start_time": 100.0,
        })
        namespace, calls = self._namespace(state, [125.0])
        namespace["_submit_answer"]("B")

        self.assertEqual(state.exercise_total, 1)
        self.assertEqual(state.exercise_correct, 0)
        self.assertEqual(state.exercise_score, 0)
        self.assertEqual(state.exercise_index, 1)
        self.assertEqual(state.exercise_current["answer"], "D")
        self.assertEqual(calls, [])

    def test_invalid_answer_does_not_consume_question(self):
        state = SessionState({
            "exercise_current": {"items": ["A", "B"], "answer": "B"},
            "exercise_level": 1,
            "exercise_total": 0,
            "exercise_correct": 0,
            "exercise_score": 0,
            "exercise_index": 0,
            "exercise_started": True,
            "exercise_start_time": 100.0,
        })
        namespace, _ = self._namespace(state, [105.0])
        namespace["_submit_answer"]("not-an-option")

        self.assertEqual(state.exercise_total, 0)
        self.assertEqual(state.exercise_index, 0)
        self.assertEqual(state.exercise_score, 0)

    def test_finish_session_persists_summary_through_callback(self):
        state = SessionState({
            "exercise_finished": False,
            "exercise_started": True,
            "exercise_category": "Attention",
            "exercise_level": 2,
            "exercise_score": 245,
            "exercise_correct": 4,
            "exercise_total": 5,
            "exercise_start_time": 100.0,
            "exercise_history": [],
        })
        namespace, _ = self._namespace(state, [112.0])
        saved = []

        namespace["_finish_session"](saved.append)

        self.assertFalse(state.exercise_started)
        self.assertTrue(state.exercise_finished)
        self.assertEqual(len(state.exercise_history), 1)
        self.assertEqual(saved, state.exercise_history)
        self.assertEqual(saved[0]["category"], "Attention")
        self.assertEqual(saved[0]["level"], 2)
        self.assertEqual(saved[0]["score"], 245)
        self.assertEqual(saved[0]["correct"], 4)
        self.assertEqual(saved[0]["total"], 5)
        self.assertEqual(saved[0]["accuracy"], 80)
        self.assertEqual(saved[0]["time"], 12)

    def test_timeout_advances_final_question_to_completion(self):
        state = SessionState({
            "exercise_current": {"items": ["A"], "answer": "A"},
            "exercise_level": 1,
            "exercise_total": 4,
            "exercise_correct": 2,
            "exercise_score": 200,
            "exercise_index": 4,
            "exercise_started": True,
            "exercise_start_time": 100.0,
            "exercise_category": "Attention",
            "exercise_history": [],
            "exercise_finished": False,
        })
        namespace, _ = self._namespace(state, [125.0])
        namespace["_expire_current_question"]()

        self.assertEqual(state.exercise_total, 5)
        self.assertEqual(state.exercise_index, 5)
        self.assertTrue(state.exercise_finished)
        self.assertFalse(state.exercise_started)
        self.assertEqual(len(state.exercise_history), 1)
        self.assertEqual(state.exercise_history[0]["correct"], 2)


if __name__ == "__main__":
    unittest.main()
