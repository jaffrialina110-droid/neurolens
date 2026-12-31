import unittest

from modules.consciousness_framework import (
    METHODS, THEORIES, Theory, get_method, get_theory,
    interpretation_guardrails, search_theories, validate_theory,
)


class ConsciousnessFrameworkTests(unittest.TestCase):
    def test_theories_have_required_fields(self):
        self.assertGreaterEqual(len(THEORIES), 5)
        for theory in THEORIES:
            self.assertEqual(validate_theory(theory), [])

    def test_lookup_and_search(self):
        self.assertEqual(get_theory("gnw").name, "Global Neuronal Workspace")
        self.assertIsNone(get_theory("unknown"))
        self.assertTrue(search_theories("metacognitive"))
        self.assertEqual(len(search_theories("")), len(THEORIES))

    def test_methods_have_strengths_and_limitations(self):
        self.assertGreaterEqual(len(METHODS), 4)
        for method in METHODS:
            self.assertTrue(method.what_it_measures)
            self.assertTrue(method.strengths)
            self.assertTrue(method.limitations)
        self.assertEqual(get_method("fmri").name, "fMRI")

    def test_guardrails_separate_ai_capability_from_subjective_experience(self):
        rules = " ".join(interpretation_guardrails()).casefold()
        self.assertIn("ai system", rules)
        self.assertIn("single behavioural", rules)

    def test_invalid_theory_type_rejected(self):
        with self.assertRaises(TypeError):
            validate_theory("not a theory")

    def test_missing_prediction_rejected(self):
        bad = Theory("bad", "Bad", "Idea", (), ("Question",), "Caution")
        self.assertTrue(validate_theory(bad))


if __name__ == "__main__":
    unittest.main()
