"""Regression tests for the active Brain Explorer page content and routing."""

import ast
import unittest
from pathlib import Path


APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


def load_app_tree():
    return ast.parse(APP_PATH.read_text(encoding="utf-8"))


def find_assignment(tree, name):
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            if any(isinstance(target, ast.Name) and target.id == name
                   for target in node.targets):
                return node.value
    raise AssertionError(f"Assignment {name!r} was not found")


class BrainExplorerContentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tree = load_app_tree()
        cls.regions = ast.literal_eval(find_assignment(cls.tree, "BRAIN_REGIONS"))

    def test_active_brain_explorer_has_six_complete_region_entries(self):
        self.assertEqual(len(self.regions), 6)
        for name, data in self.regions.items():
            with self.subTest(region=name):
                self.assertTrue(data["location"].strip())
                self.assertGreaterEqual(len(data["functions"]), 3)
                self.assertTrue(data["explanation"].strip())
                self.assertTrue(data["connection"].strip())

    def test_explore_brain_route_points_to_active_page_function(self):
        page_map = ast.literal_eval(find_assignment(self.tree, "NEUROLENS_PAGE_FUNCTIONS"))
        self.assertIn("page_brain_explorer", page_map["Explore Brain"])

        functions = {
            node.name: node
            for node in self.tree.body
            if isinstance(node, ast.FunctionDef)
        }
        self.assertIn("page_brain_explorer", functions)
        referenced_names = {
            node.id for node in ast.walk(functions["page_brain_explorer"])
            if isinstance(node, ast.Name)
        }
        self.assertIn("BRAIN_REGIONS", referenced_names)

    def test_explanations_emphasize_distributed_networks(self):
        page = next(
            node for node in self.tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "page_brain_explorer"
        )
        string_literals = [
            node.value for node in ast.walk(page)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
        ]
        page_text = " ".join(string_literals).lower()
        self.assertIn("distributed", page_text)
        self.assertIn("network", page_text)


if __name__ == "__main__":
    unittest.main()
