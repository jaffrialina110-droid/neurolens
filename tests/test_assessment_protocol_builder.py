import unittest
from modules.assessment_protocol_builder import MeasureSpec,ResearchProtocol,validate_measure,validate_protocol,protocol_readiness,score_observation,data_quality_flags

class AssessmentProtocolBuilderTests(unittest.TestCase):
 def measure(self,**kw):
  d=dict(measure_id="att-01",name="Sustained attention task",domain="attention",method="reaction_time_task",scoring_type="median_reaction_time",unit="milliseconds",task_version="v1.0",instructions="Respond to each target.",min_value=100,max_value=2000);d.update(kw);return MeasureSpec(**d)
 def protocol(self,**kw):
  d=dict(protocol_id="NP-001",title="Attention study",version="1.0",research_question="How does task demand relate to sustained attention?",target_population="Adults aged 18 and over",measures=(self.measure(),),ethics_status="approved",data_management_plan=True,status="approved_for_research");d.update(kw);return ResearchProtocol(**d)
 def test_valid_measure(self): self.assertEqual(validate_measure(self.measure()),[])
 def test_invalid_measure_range(self): self.assertIn("Minimum value cannot exceed maximum value.",validate_measure(self.measure(min_value=3000,max_value=1000)))
 def test_approved_protocol_requires_ethics_and_dmp(self):
  e=validate_protocol(self.protocol(ethics_status="pending",data_management_plan=False));self.assertTrue(any("ethics approval" in x.lower() for x in e));self.assertTrue(any("data management" in x.lower() for x in e))
 def test_ready_for_review_is_not_auto_approval(self):
  p=self.protocol(status="review_required");r=protocol_readiness(p);self.assertTrue(r["ready_for_review"]);self.assertEqual(r["status"],"review_required")
 def test_consent_required(self): self.assertTrue(any("informed consent" in x.lower() for x in validate_protocol(self.protocol(consent_required=False))))
 def test_scoring_descriptive_only(self): self.assertIn("Descriptive value only",score_observation(self.measure(),520)["interpretation"])
 def test_out_of_range_rejected(self): self.assertFalse(score_observation(self.measure(),2500)["valid"])
 def test_quality_flags(self): self.assertTrue(any("consent not confirmed" in x.lower() for x in data_quality_flags({})));self.assertGreaterEqual(len(data_quality_flags({})),5)
 def test_deviation_flagged(self):
  r={"participant_code":"P-01","measure_id":"att-01","task_version":"v1","recorded_at":"2026-12-31","device_context":"tablet","consent_confirmed":True,"protocol_deviation":True};self.assertTrue(any("deviation" in x for x in data_quality_flags(r)))
if __name__=="__main__": unittest.main()
