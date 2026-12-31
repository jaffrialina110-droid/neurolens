import unittest

from modules.neuroplasticity_engine import (
    CONCEPTS, LEARNING_STAGES, LearningStage,
    get_concept, get_learning_stage, learning_plan,
    search_concepts, validate_learning_stage,
)


class NeuroplasticityEngineTests(unittest.TestCase):
    def test_concepts_are_available_and_described(self):
        self.assertGreaterEqual(len(CONCEPTS), 6)
        for concept in CONCEPTS:
            self.assertTrue(concept.description)
            self.assertTrue(concept.research_context)
            self.assertTrue(concept.limitations)

    def test_lookup_and_search(self):
        self.assertEqual(get_concept("ltp").name, "Long-term potentiation (LTP)")
        self.assertIsNone(get_concept("unknown"))
        self.assertTrue(search_concepts("myelin"))
        self.assertEqual(len(search_concepts("")), len(CONCEPTS))

    def test_learning_stages_are_valid(self):
        self.assertGreaterEqual(len(LEARNING_STAGES), 5)
        for stage in LEARNING_STAGES:
            self.assertEqual(validate_learning_stage(stage), [])
        self.assertEqual(get_learning_stage("transfer").title, "Transfer and generalization")

    def test_learning_plan_requires_skill_and_has_all_stages(self):
        self.assertEqual(len(learning_plan("memory recall")), len(LEARNING_STAGES))
        with self.assertRaises(ValueError):
            learning_plan("  ")

    def test_invalid_stage_type_rejected(self):
        with self.assertRaises(TypeError):
            validate_learning_stage("invalid")

    def test_missing_stage_field_rejected(self):
        bad = LearningStage("bad", "Bad", "Purpose", "", "Reflect")
        self.assertTrue(validate_learning_stage(bad))


if __name__ == "__main__":
    unittest.main()
