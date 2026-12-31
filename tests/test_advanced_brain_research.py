import unittest

from modules.advanced_brain_research import (
    CIRCUIT_MODELS,
    CircuitModel,
    get_circuit_model,
    pathway_edges,
    search_circuit_models,
    validate_circuit_model,
)


class AdvancedBrainResearchTests(unittest.TestCase):
    def test_catalog_models_are_valid(self):
        self.assertGreaterEqual(len(CIRCUIT_MODELS), 6)
        for model in CIRCUIT_MODELS:
            self.assertEqual(validate_circuit_model(model), [])

    def test_lookup_known_and_unknown_model(self):
        self.assertIsNotNone(get_circuit_model("cstc_direct"))
        self.assertIsNone(get_circuit_model("not-a-model"))

    def test_search_by_name_and_system(self):
        self.assertEqual(search_circuit_models("hippocampal")[0].model_id, "hippocampal_memory")
        self.assertTrue(search_circuit_models(system="large-scale"))

    def test_pathway_edges_are_declared_and_directional(self):
        model = get_circuit_model("cstc_hyperdirect")
        self.assertEqual(pathway_edges(model)[0][:2], ("Cortex", "STN"))

    def test_rejects_pathway_with_undeclared_node(self):
        bad = CircuitModel(
            "bad", "Bad", "Test", ("A", "B"), (("A", "C", "relation"),),
            "summary", "scope", "limits"
        )
        self.assertTrue(validate_circuit_model(bad))

    def test_invalid_type_rejected(self):
        with self.assertRaises(TypeError):
            validate_circuit_model("not a model")


if __name__ == "__main__":
    unittest.main()
