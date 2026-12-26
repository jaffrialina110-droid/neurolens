"""Regression tests for the Perception and Reward experiment tasks."""

import ast
import random
import unittest
from pathlib import Path


class PerceptionRewardExperimentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = (
            Path(__file__).resolve().parents[1]
            / "modules"
            / "experiments.py"
        )
        tree = ast.parse(source.read_text(encoding="utf-8"))
        wanted = {
            "_build_perception_trial",
            "_best_expected_value_option",
        }
        functions = [
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name in wanted
        ]
        module = ast.Module(body=functions, type_ignores=[])
        ast.fix_missing_locations(module)
        cls.namespace = {"random": random}
        exec(compile(module, str(source), "exec"), cls.namespace)
        cls.source = source.read_text(encoding="utf-8")

    def test_perception_trial_has_two_different_counts_and_correct_target(self):
        build_trial = self.namespace["_build_perception_trial"]
        for _ in range(100):
            trial = build_trial()
            self.assertIn(trial["left_count"], range(3, 8))
            self.assertIn(trial["right_count"], range(3, 8))
            self.assertNotEqual(trial["left_count"], trial["right_count"])
            expected = (
                "Left"
                if trial["left_count"] > trial["right_count"]
                else "Right"
            )
            self.assertEqual(trial["target"], expected)

    def test_reward_choice_uses_probability_weighted_reward(self):
        best = self.namespace["_best_expected_value_option"]
        options = [
            {"name": "A", "probability": 0.80, "reward": 10},
            {"name": "B", "probability": 0.40, "reward": 25},
            {"name": "C", "probability": 0.20, "reward": 60},
        ]
        self.assertEqual(best(options)["name"], "C")

    def test_reward_helper_rejects_invalid_probability(self):
        best = self.namespace["_best_expected_value_option"]
        with self.assertRaises(ValueError):
            best([{"name": "bad", "probability": 1.5, "reward": 10}])

    def test_reward_helper_rejects_empty_options(self):
        best = self.namespace["_best_expected_value_option"]
        with self.assertRaises(ValueError):
            best([])

    def test_neuro_games_page_is_registered_and_uses_experiment_views(self):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        app_tree = ast.parse(app_path.read_text(encoding="utf-8"))
        page = next(
            node for node in app_tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "page_neuro_games"
        )
        called = {
            node.func.id
            for node in ast.walk(page)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        }
        self.assertTrue({
            "render_daily_experiment",
            "render_experiment_library",
            "render_experiment_progress",
        }.issubset(called))

        source = app_path.read_text(encoding="utf-8")
        self.assertIn('"NeuroGames": ("page_neuro_games",)', source)
        self.assertIn('"NeuroGames",', source)

    def test_daily_experiment_accepts_account_persistence_callback(self):
        module_tree = ast.parse(self.source)
        daily = next(
            node for node in module_tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "render_daily_experiment"
        )
        arguments = [arg.arg for arg in daily.args.args]
        self.assertEqual(arguments[-1], "persist_result")
        callback_calls = [
            node for node in ast.walk(daily)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "persist_result"
        ]
        self.assertTrue(callback_calls)
        self.assertGreaterEqual(len(callback_calls[0].args), 3)

    def test_neuro_games_passes_authenticated_account_save_callback(self):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        app_tree = ast.parse(app_path.read_text(encoding="utf-8"))
        page = next(
            node for node in app_tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "page_neuro_games"
        )
        daily_calls = [
            node for node in ast.walk(page)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "render_daily_experiment"
        ]
        self.assertEqual(len(daily_calls), 1)
        keywords = {item.arg: item.value for item in daily_calls[0].keywords}
        self.assertIn("persist_result", keywords)
        self.assertIsInstance(keywords["persist_result"], ast.IfExp)
        self.assertIsInstance(keywords["persist_result"].body, ast.Name)
        self.assertEqual(
            keywords["persist_result"].body.id,
            "save_challenge_result",
        )

    def test_both_tasks_are_registered_in_experiment_dispatcher(self):
        tree = ast.parse(self.source)
        dispatcher = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "run_experiment_task"
        )
        calls = {
            node.func.id
            for node in ast.walk(dispatcher)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        }
        self.assertIn("perception_task", calls)
        self.assertIn("reward_task", calls)
        self.assertIn("def perception_task(", self.source)
        self.assertIn("def reward_task(", self.source)

    def test_saved_neuro_games_results_use_authenticated_session_owner(self):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(app_path.read_text(encoding="utf-8"))
        saver = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "save_challenge_result"
        )
        args = [arg.arg for arg in saver.args.args]
        self.assertEqual(args, ["challenge_type", "score", "details"])
        calls = [
            node for node in ast.walk(saver)
            if isinstance(node, ast.Call)
        ]
        self.assertTrue(any(
            isinstance(call.func, ast.Name)
            and call.func.id == "require_login"
            for call in calls
        ))
        owner_references = [
            node for node in ast.walk(saver)
            if isinstance(node, ast.Attribute)
            and node.attr == "user_id"
            and isinstance(node.value, ast.Attribute)
            and node.value.attr == "session_state"
        ]
        self.assertTrue(
            owner_references,
            "Saved challenge ownership must come from the authenticated session.",
        )

    def test_progress_dashboard_reads_challenge_history_for_current_user(self):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(app_path.read_text(encoding="utf-8"))
        dashboard = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "page_progress_dashboard"
        )
        source = ast.unparse(dashboard)
        self.assertIn("FROM challenge_results", source)
        self.assertIn("WHERE user_id = ?", source)
        self.assertIn("user_id", source)
        self.assertIn("challenge_type", source)


if __name__ == "__main__":
    unittest.main()
