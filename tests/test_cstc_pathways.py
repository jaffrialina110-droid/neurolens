"""Regression tests for NeuroLens structural CSTC pathway definitions."""

import ast
import unittest
from pathlib import Path


APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


def app_tree():
    return ast.parse(APP_PATH.read_text(encoding="utf-8"))


def assignment_value(tree, name):
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == name
            for target in node.targets
        ):
            return node.value
    raise AssertionError(f"Could not find {name}")


class CSTCPathwayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tree = app_tree()
        cls.pathways = ast.literal_eval(
            assignment_value(cls.tree, "CSTC_PATHWAYS")
        )

    def test_three_structural_pathways_are_defined(self):
        self.assertEqual(
            set(self.pathways),
            {"Direct Pathway", "Indirect Pathway", "Hyperdirect Pathway"},
        )

    def test_each_pathway_has_direction_and_ordered_explanatory_steps(self):
        for name, pathway in self.pathways.items():
            with self.subTest(pathway=name):
                self.assertTrue(pathway["summary"].strip())
                self.assertTrue(pathway["direction"].strip())
                self.assertGreaterEqual(len(pathway["steps"]), 4)
                self.assertEqual(
                    pathway["direction"].count("→"),
                    len(pathway["steps"]) - 1,
                )
                for node, explanation in pathway["steps"]:
                    self.assertTrue(node.strip())
                    self.assertTrue(explanation.strip())

    def test_direct_indirect_and_hyperdirect_nodes_are_distinguished(self):
        direct_nodes = [node for node, _ in self.pathways["Direct Pathway"]["steps"]]
        indirect_nodes = [node for node, _ in self.pathways["Indirect Pathway"]["steps"]]
        hyperdirect_nodes = [node for node, _ in self.pathways["Hyperdirect Pathway"]["steps"]]

        self.assertIn("Striatum D1", direct_nodes)
        self.assertIn("Striatum D2", indirect_nodes)
        self.assertIn("GPe", indirect_nodes)
        self.assertIn("STN", indirect_nodes)
        self.assertEqual(hyperdirect_nodes[0], "Cortex")
        self.assertEqual(hyperdirect_nodes[1], "STN")
        self.assertNotIn("Striatum D1", hyperdirect_nodes)
        self.assertNotIn("Striatum D2", hyperdirect_nodes)

    def test_cstc_learning_page_is_registered_and_renders_selected_pathway(self):
        page_map = ast.literal_eval(
            assignment_value(self.tree, "NEUROLENS_PAGE_FUNCTIONS")
        )
        self.assertIn("page_cstc_learning", page_map["CSTC Circuit Learning"])

        functions = {
            node.name: node for node in self.tree.body
            if isinstance(node, ast.FunctionDef)
        }
        page = functions["page_cstc_learning"]
        calls = {
            node.func.id for node in ast.walk(page)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        }
        self.assertIn("render_cstc_pathway", calls)


if __name__ == "__main__":
    unittest.main()
