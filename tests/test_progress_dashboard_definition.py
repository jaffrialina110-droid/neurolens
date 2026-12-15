"""Regression checks for a single active progress dashboard definition."""
import unittest
from pathlib import Path


SOURCE = (Path(__file__).resolve().parents[1] / "app.py").read_text(
    encoding="utf-8"
)


class ProgressDashboardDefinitionTests(unittest.TestCase):
    def test_progress_dashboard_is_defined_once(self):
        self.assertEqual(
            SOURCE.count("def page_progress_dashboard():"),
            1,
        )

    def test_active_dashboard_retains_core_sections(self):
        start = SOURCE.index("def page_progress_dashboard():")
        next_function = SOURCE.find("\ndef ", start + 1)
        active_body = SOURCE[start:next_function if next_function != -1 else None]
        for expected in (
            "Cognitive Challenge History",
            "Research Activity",
            "Personal Journey",
            "Self-Reflection",
            "latest_self_reflection",
        ):
            with self.subTest(section=expected):
                self.assertIn(expected, active_body)


if __name__ == "__main__":
    unittest.main()


    def test_dashboard_uses_database_challenge_type_and_separates_preferences(self):
        start = SOURCE.index("def page_progress_dashboard():")
        next_function = SOURCE.find("\\ndef ", start + 1)
        active_body = SOURCE[start:next_function if next_function != -1 else None]
        self.assertIn('item.get("challenge_type", "Challenge")', active_body)
        self.assertIn('"Preference reflection (not scored)"', active_body)
        self.assertIn('item.get("score")', active_body)
        self.assertIn('pd.to_numeric(', active_body)
        self.assertIn('excluded from task-performance averages', active_body)

    def test_decision_experiment_does_not_save_a_zero_score(self):
        start = SOURCE.index("def decision_experiment():")
        end = SOURCE.find("\\ndef ", start + 1)
        body = SOURCE[start:end]
        self.assertIn('"Decision and Reward",\\n            None,', body)
        self.assertIn('result_type="preference_observation"', body)

    def test_saved_challenge_score_supports_unscored_observations(self):
        self.assertIn('None if score is None else float(score)', SOURCE)
        self.assertIn('result_type="task_performance"', SOURCE)
