import unittest

from modules.emotion_stress_engine import (
    MODELS, STRATEGIES, ResearchModel, get_model, get_strategy,
    measurement_distinctions, search_models, validate_model,
)


class EmotionStressEngineTests(unittest.TestCase):
    def test_models_are_valid(self):
        self.assertGreaterEqual(len(MODELS), 5)
        for model in MODELS:
            self.assertEqual(validate_model(model), [])

    def test_model_lookup_and_search(self):
        self.assertEqual(get_model("stress_hpa").name, "Stress response and HPA axis")
        self.assertIsNone(get_model("unknown"))
        self.assertTrue(search_models("amygdala"))
        self.assertEqual(len(search_models("")), len(MODELS))

    def test_strategies_include_boundaries(self):
        self.assertGreaterEqual(len(STRATEGIES), 4)
        for strategy in STRATEGIES:
            self.assertTrue(strategy.description)
            self.assertTrue(strategy.boundary)
        self.assertEqual(get_strategy("reappraisal").name, "Cognitive reappraisal")

    def test_measurement_types_are_distinguished(self):
        text = " ".join(measurement_distinctions()).casefold()
        self.assertIn("self-report", text)
        self.assertIn("physiological", text)
        self.assertIn("not clinical diagnosis", text)

    def test_invalid_model_type_rejected(self):
        with self.assertRaises(TypeError):
            validate_model("not a model")

    def test_missing_model_fields_rejected(self):
        bad = ResearchModel("bad", "Bad", "Description", ("A",), (), "")
        self.assertTrue(validate_model(bad))


if __name__ == "__main__":
    unittest.main()
