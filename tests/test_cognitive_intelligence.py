import unittest

from modules.cognitive_intelligence import (
    CognitiveObservation,
    compare_observation_types,
    research_eligible_observations,
    summarize_by_domain,
    validate_observation,
)


def observation(**overrides):
    values = dict(
        observation_id="O-1", domain="attention",
        data_type="task_observation", instrument_name="Task A",
        recorded_at="2026-12-31", score=70, score_unit="percent",
        visibility="private", consent_for_research=False, demo_record=False,
    )
    values.update(overrides)
    return CognitiveObservation(**values)


class CognitiveIntelligenceTests(unittest.TestCase):
    def test_valid_task_observation(self):
        self.assertEqual(validate_observation(observation()), [])

    def test_self_report_cannot_be_mislabeled_as_task_domain(self):
        errors = validate_observation(observation(data_type="self_report"))
        self.assertTrue(any("explicitly self-reported domain" in item for item in errors))

    def test_research_visibility_requires_explicit_consent(self):
        errors = validate_observation(observation(visibility="research_opt_in"))
        self.assertIn("explicit research consent is required", errors)

    def test_demo_records_must_remain_private(self):
        errors = validate_observation(observation(
            demo_record=True, visibility="public_aggregate", consent_for_research=True
        ))
        self.assertIn("demo records must remain private", errors)

    def test_research_eligibility_excludes_nonconsenting_and_demo(self):
        eligible = observation(
            visibility="research_opt_in", consent_for_research=True
        )
        demo = observation(
            observation_id="O-2", visibility="research_opt_in",
            consent_for_research=True, demo_record=True
        )
        self.assertEqual(research_eligible_observations([eligible, demo]), [eligible])

    def test_summary_and_comparison_keep_types_separate(self):
        task = observation()
        report = observation(
            observation_id="O-2", domain="emotion_self_report",
            data_type="self_report", instrument_name="Reflection",
        )
        summary = summarize_by_domain([task, report])
        self.assertEqual(summary["attention"]["task_observation_count"], 1)
        self.assertEqual(summary["emotion_self_report"]["self_report_count"], 1)
        compared = compare_observation_types([task, report])
        self.assertEqual(len(compared["task_observation"]), 1)
        self.assertEqual(len(compared["self_report"]), 1)
        self.assertEqual(compared["research_measure"], [])


if __name__ == "__main__":
    unittest.main()
