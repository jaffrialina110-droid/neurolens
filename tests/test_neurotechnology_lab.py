import unittest
from dataclasses import replace
from modules.neurotechnology_lab import (HealthInnovation,SafetyRisk,ValidationStudy,EvidenceRecord,RegulatoryRecord,
 validate_innovation,discoverable_innovations,validate_risk,validate_study,validate_evidence,validate_regulatory_record,readiness_check)

class NeurotechnologyLabTests(unittest.TestCase):
 def setUp(self):
  self.item=HealthInnovation("n1","Attention support app","A prototype for structured attention exercises","mobile_app","concept","Support self-directed learning","Adults","PK","owner1",True,False,("none",),"https://example.org/app")
  self.risk=SafetyRisk("r1","n1","privacy","Potential collection of sensitive information","Collect minimum data and obtain consent","owner1")
  self.study=ValidationStudy("s1","n1","usability","Can users understand the interface?","v1","approved","approved_form_ready","Adult volunteers","planned")
 def test_innovation_validation(self): self.assertEqual(validate_innovation(self.item),[])
 def test_public_listing_requires_opt_in_and_non_demo(self):
  self.assertEqual(len(discoverable_innovations([self.item])),1)
  self.assertEqual(discoverable_innovations([replace(self.item,listing_consent=False)]),())
  self.assertEqual(discoverable_innovations([replace(self.item,demo_record=True)]),())
 def test_risk_requires_owner_and_mitigation(self):
  self.assertEqual(validate_risk(self.risk),[])
  self.assertTrue(validate_risk(replace(self.risk,accountable_owner="")))
 def test_study_blocks_start_without_ethics_and_consent(self):
  self.assertEqual(validate_study(replace(self.study,status="active")),[])
  self.assertTrue(validate_study(replace(self.study,status="active",ethics_status="submitted")))
  self.assertTrue(validate_study(replace(self.study,status="active",consent_status="required")))
 def test_evidence_requires_reviewer_for_independent_review(self):
  evidence=EvidenceRecord("e1","n1","bench_test","Bench testing completed","https://example.org/evidence","independently_reviewed","Reviewer A")
  self.assertEqual(validate_evidence(evidence),[])
  self.assertTrue(validate_evidence(replace(evidence,reviewer="")))
 def test_regulatory_approval_requires_reviewer_and_date(self):
  record=RegulatoryRecord("n1","Pakistan","Classification review","cleared_or_approved","Reviewer A","2026-12-01")
  self.assertEqual(validate_regulatory_record(record),[])
  self.assertTrue(validate_regulatory_record(replace(record,review_date="bad")))
 def test_sensitive_data_requires_ethics_and_consent_determination(self):
  item=replace(self.item,data_types=("health_data",))
  self.assertFalse(readiness_check(item,[self.risk],[],[],[])["ready_for_internal_review"])
 def test_readiness_is_not_regulatory_approval(self):
  result=readiness_check(self.item,[self.risk],[self.study],[],[])
  self.assertTrue(result["ready_for_internal_review"])
  self.assertIn("not clinical validation",result["disclaimer"])

if __name__=="__main__": unittest.main()
