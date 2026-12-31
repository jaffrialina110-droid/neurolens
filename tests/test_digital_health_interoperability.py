import unittest
from dataclasses import replace
from modules.digital_health_interoperability import (InteroperabilityProfile,ExchangeGovernance,validate_profile,validate_governance,exchange_readiness,discoverable_profiles)

class InteroperabilityTests(unittest.TestCase):
 def setUp(self):
  self.profile=InteroperabilityProfile("p1","Research observation exchange","R4",("Observation","DiagnosticReport"),"research","pseudonymous","https_api","PK","owner",True,False,"design_review","https://example.org/fhir")
  self.governance=ExchangeGovernance("p1","Documented project basis","approved","approved",("tls","oauth2","audit_log","purpose_limitation","minimum_necessary"),True,"retention-v1","security officer")
 def test_valid_profile(self): self.assertEqual(validate_profile(self.profile),[])
 def test_rejects_unsupported_fhir_and_resource(self):
  self.assertTrue(validate_profile(replace(self.profile,fhir_version="R3")))
  self.assertTrue(validate_profile(replace(self.profile,resource_types=("Unknown",))))
 def test_https_required_for_source(self): self.assertTrue(validate_profile(replace(self.profile,source_url="http://example.org")))
 def test_governance_requires_minimization_and_controls(self):
  self.assertEqual(validate_governance(self.governance),[])
  self.assertTrue(validate_governance(replace(self.governance,data_minimization_review=False)))
 def test_research_sensitive_exchange_requires_ethics_and_consent(self):
  self.assertFalse(exchange_readiness(self.profile,self.governance)["blockers"])
  blocked=exchange_readiness(self.profile,replace(self.governance,ethics_status="not_assessed"))
  self.assertFalse(blocked["ready_for_design_review"])
 def test_profile_governance_ids_must_match(self):
  self.assertTrue(exchange_readiness(self.profile,replace(self.governance,profile_id="other"))["blockers"])
 def test_public_discovery_requires_consent_and_non_demo(self):
  self.assertEqual(discoverable_profiles([self.profile]),(self.profile,))
  self.assertEqual(discoverable_profiles([replace(self.profile,listing_consent=False)]),())
  self.assertEqual(discoverable_profiles([replace(self.profile,demo_record=True)]),())

if __name__=="__main__": unittest.main()
