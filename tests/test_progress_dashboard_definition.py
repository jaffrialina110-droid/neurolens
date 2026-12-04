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
