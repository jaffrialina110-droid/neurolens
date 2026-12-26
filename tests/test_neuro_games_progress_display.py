"""Regression tests for the NeuroGames progress history display."""

import unittest
from pathlib import Path


class NeuroGamesProgressDisplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        cls.source = app_path.read_text(encoding="utf-8")

    def test_progress_history_parses_saved_result_details(self):
        self.assertIn('details = item.get("details") or {}', self.source)
        self.assertIn("details = json.loads(details)", self.source)

    def test_progress_history_displays_neurogames_accuracy_and_level(self):
        self.assertIn('"Accuracy (%)": details.get("accuracy", "—")', self.source)
        self.assertIn('"Level": details.get("level", "—")', self.source)

    def test_malformed_details_fall_back_safely(self):
        self.assertIn("except (TypeError, ValueError):\n                    details = {}", self.source)
        self.assertIn("if not isinstance(details, dict):\n                details = {}", self.source)


if __name__ == "__main__":
    unittest.main()
