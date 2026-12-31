import unittest
from dataclasses import replace
from modules.research_quality_reproducibility import (
 ProtocolRecord,ReproducibilityManifest,EvidenceClaim,validate_protocol,
 reproducibility_checklist,validate_evidence_claim,evidence_summary,
)

class ResearchQualityTests(unittest.TestCase):
 def setUp(self):
  self.protocol=ProtocolRecord("P-1","Attention and learning","1.0","Does spaced practice affect recall?","Spaced practice will improve recall.","Delayed recall","AP-1",status="approved",ethics_status="approved",consent_model_defined=True)
  self.manifest=ReproducibilityManifest("1.0","AP-1","git:abc123","Python 3.11; Linux","DD-1","42","sha256:0123456789abcdef","ETH-1","CONSENT-1",True,False)
  self.claim=EvidenceClaim("C-1","Spaced practice was associated with higher recall.","associational","analysed","https://example.org/paper","Observational design; residual confounding possible.","reviewer")
 def test_valid_protocol(self): self.assertEqual(validate_protocol(self.protocol),[])
 def test_approved_protocol_requires_ethics(self):
  self.assertTrue(validate_protocol(replace(self.protocol,ethics_status="pending")))
 def test_consent_model_required(self):
  self.assertTrue(validate_protocol(replace(self.protocol,consent_model_defined=False)))
 def test_preregistration_requires_https(self):
  self.assertTrue(validate_protocol(replace(self.protocol,preregistration_url="http://example.org")))
 def test_manifest_complete(self): self.assertTrue(reproducibility_checklist(self.manifest)["complete"])
 def test_manifest_missing_fields_reported(self):
  result=reproducibility_checklist(replace(self.manifest,code_version=""))
  self.assertIn("code_version",result["missing"])
 def test_missing_deviation_log_warns(self):
  result=reproducibility_checklist(replace(self.manifest,deviations_documented=False))
  self.assertTrue(any("deviations" in x for x in result["warnings"]))
 def test_evidence_claim_requires_https(self):
  self.assertTrue(validate_evidence_claim(replace(self.claim,source_url="http://example.org")))
 def test_evidence_summary_excludes_demo(self):
  result=evidence_summary([self.claim,replace(self.claim,claim_id="D-1",demo_record=True)])
  self.assertEqual(result["valid_claims"],1)
  self.assertEqual(result["by_evidence_state"]["analysed"],1)
 def test_claim_type_validation(self):
  self.assertTrue(validate_evidence_claim(replace(self.claim,claim_type="guess")))
if __name__=="__main__": unittest.main()
