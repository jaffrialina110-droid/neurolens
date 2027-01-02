import unittest
from dataclasses import replace
from modules.research_transparency_integrity import (
 TransparencyDeclaration,PeerReviewRecord,IntegrityCase,validate_transparency,
 peer_review_readiness,validate_integrity_case,integrity_case_summary,
)
class ResearchTransparencyTests(unittest.TestCase):
 def setUp(self):
  self.declaration=TransparencyDeclaration("T-1","University grant","No conflicts declared","Available on request","Repository planned","Materials on request","Not preregistered","No deviations reported")
  self.review=PeerReviewRecord("R-1","M-1","REV-1",True,True,"double_blind",status="report_submitted",report_reference="secure-review-record-1")
  self.case=IntegrityCase("I-1","correction","A published table requires correction.","https://journal.example.org/article","Independent editor",status="under_independent_review")
 def test_valid_transparency(self): self.assertEqual(validate_transparency(self.declaration),[])
 def test_transparency_requires_explicit_conflict_declaration(self):
  self.assertTrue(validate_transparency(replace(self.declaration,conflicts_of_interest="")))
 def test_transparency_state_validation(self):
  self.assertTrue(validate_transparency(replace(self.declaration,evidence_state="confirmed")))
 def test_review_ready(self): self.assertTrue(peer_review_readiness(self.review)["ready"])
 def test_review_requires_consent(self):
  self.assertIn("reviewer invitation acceptance/consent is required",peer_review_readiness(replace(self.review,invitation_consent=False))["blockers"])
 def test_review_requires_confidentiality(self):
  self.assertFalse(peer_review_readiness(replace(self.review,confidentiality_acknowledged=False))["ready"])
 def test_submitted_report_requires_reference(self):
  self.assertFalse(peer_review_readiness(replace(self.review,report_reference=""))["ready"])
 def test_valid_integrity_case(self): self.assertEqual(validate_integrity_case(self.case),[])
 def test_integrity_case_requires_https(self):
  self.assertTrue(validate_integrity_case(replace(self.case,source_url="http://journal.example.org")))
 def test_summary_excludes_demo_and_does_not_find_misconduct(self):
  result=integrity_case_summary([self.case,replace(self.case,case_id="D-1",demo_record=True)])
  self.assertEqual(result["case_count"],1)
  self.assertFalse(result["automated_misconduct_finding"])
if __name__=="__main__": unittest.main()
