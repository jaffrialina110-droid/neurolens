"""Static integrity checks for the NeuroLens Streamlit entry point."""

import ast
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "app.py"


class NavigationIntegrityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = APP.read_text(encoding="utf-8")
        cls.tree = ast.parse(cls.source)
        cls.functions = {
            node.name
            for node in cls.tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        }
        cls.navigation = next(
            node.value
            for node in cls.tree.body
            if isinstance(node, ast.Assign)
            and any(
                isinstance(target, ast.Name)
                and target.id == "NEUROLENS_PAGE_FUNCTIONS"
                for target in node.targets
            )
        )

    def test_every_navigation_target_has_a_page_function(self):
        self.assertIsInstance(self.navigation, ast.Dict)
        missing = []
        for key, value in zip(self.navigation.keys, self.navigation.values):
            page = ast.literal_eval(key)
            candidates = ast.literal_eval(value)
            if not any(name in self.functions for name in candidates):
                missing.append((page, candidates))
        self.assertEqual(missing, [], f"Navigation targets missing: {missing}")

    def test_official_logo_asset_exists(self):
        self.assertTrue(
            (ROOT / "neurolens_logo.png").is_file(),
            "app.py requires neurolens_logo.png beside it",
        )

    def test_there_is_exactly_one_application_startup_block(self):
        blocks = [
            node for node in self.tree.body
            if isinstance(node, ast.If)
            and isinstance(node.test, ast.Compare)
            and isinstance(node.test.left, ast.Name)
            and node.test.left.id == "__name__"
        ]
        self.assertEqual(len(blocks), 1)

    def test_new_learning_modules_are_defined(self):
        expected = {
            "page_private_ask_ayna",
            "page_mood_behaviour",
            "page_brain_exercises",
            "page_neurosocial",
            "page_forum",
            "page_eye_tracking",
            "page_eeg_lab",
            "page_payment_demo",
        }
        self.assertTrue(expected.issubset(self.functions))


if __name__ == "__main__":
    unittest.main()
