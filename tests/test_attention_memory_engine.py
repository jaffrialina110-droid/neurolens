import unittest
from modules.attention_memory_engine import (
    CognitiveFunctionObservation, DOMAINS, MODEL_CATALOGUE,
    validate_observation, research_eligible, separate_observation_groups,
)

class AttentionMemoryEngineTests(unittest.TestCase):
    def make(self, **kwargs):
        data = dict(domain="working_memory", observation_type="task_observation",
                    method="n-back task", value=0.82, unit="accuracy",
                    visibility="private")
        data.update(kwargs)
        return CognitiveFunctionObservation(**data)

    def test_domain_catalogue_and_models_exist(self):
        self.assertIn("attention", DOMAINS)
        self.assertIn("decision_making", DOMAINS)
        self.assertGreaterEqual(len(MODEL_CATALOGUE), 5)

    def test_valid_private_task_observation(self):
        self.assertEqual(validate_observation(self.make()), [])

    def test_unknown_domain_rejected(self):
        self.assertIn("Unknown cognitive domain.", validate_observation(self.make(domain="IQ")))

    def test_self_report_must_be_labelled(self):
        item = self.make(observation_type="self_report", method="questionnaire")
        self.assertTrue(any("self-report" in e for e in validate_observation(item)))

    def test_research_measure_requires_consent(self):
        item = self.make(observation_type="research_measure")
        self.assertFalse(research_eligible(item))
        self.assertTrue(any("consent" in e.lower() for e in validate_observation(item)))

    def test_opted_in_research_measure_eligible(self):
        item = self.make(observation_type="research_measure", consent=True, visibility="research_opt_in")
        self.assertTrue(research_eligible(item))

    def test_demo_record_never_public_or_research(self):
        item = self.make(consent=True, visibility="public_aggregate", demo_record=True)
        self.assertFalse(research_eligible(item))
        self.assertTrue(validate_observation(item))

    def test_groups_remain_separate(self):
        items = [self.make(), self.make(observation_type="self_report", method="self-report questionnaire")]
        groups = separate_observation_groups(items)
        self.assertEqual(len(groups["task_observation"]), 1)
        self.assertEqual(len(groups["self_report"]), 1)
        self.assertEqual(len(groups["research_measure"]), 0)

if __name__ == "__main__":
    unittest.main()
