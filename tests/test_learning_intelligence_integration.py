import unittest
from modules.learning_intelligence_integration import (
    LEARNING_STAGES, COGNITIVE_DOMAINS, LearningPlan,
    validate_learning_plan, separate_evidence, domain_coverage,
)

class LearningIntelligenceIntegrationTests(unittest.TestCase):
    def test_learning_pathway_has_six_ordered_stages(self):
        self.assertEqual(len(LEARNING_STAGES), 6)
        self.assertEqual(LEARNING_STAGES[0][0], "baseline")
        self.assertEqual(LEARNING_STAGES[-1][0], "maintenance")

    def test_core_domains_present(self):
        self.assertTrue({"attention", "memory", "executive_function", "learning", "decision_making"} <= set(COGNITIVE_DOMAINS))

    def test_valid_learning_plan(self):
        plan = LearningPlan("Improve recall of course material", "memory", "retrieval", "Spaced retrieval", 7)
        self.assertEqual(validate_learning_plan(plan), [])

    def test_invalid_plan_rejected(self):
        plan = LearningPlan("", "unknown", "fast_track", "", 0)
        self.assertEqual(len(validate_learning_plan(plan)), 5)

    def test_evidence_types_are_kept_separate(self):
        records = [
            {"evidence_type": "task_observation", "domain": "attention"},
            {"evidence_type": "self_report", "domain": "attention"},
            {"evidence_type": "research_measure", "domain": "memory"},
        ]
        groups = separate_evidence(records)
        self.assertEqual([len(groups[k]) for k in ("task_observation", "self_report", "research_measure")], [1, 1, 1])

    def test_domain_coverage_is_count_not_score(self):
        records = [{"domain": "memory"}, {"domain": "memory"}, {"domain": "attention"}]
        coverage = domain_coverage(records)
        self.assertEqual(coverage["memory"], 2)
        self.assertEqual(coverage["attention"], 1)
        self.assertEqual(coverage["executive_function"], 0)

if __name__ == "__main__":
    unittest.main()
