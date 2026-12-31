import unittest
from dataclasses import replace
from modules.funding_discovery import (FundingOpportunity,ApplicantProfile,OpportunityApplication,
 validate_opportunity,eligibility_match,search_opportunities,validate_application,deadline_status)

class FundingDiscoveryTests(unittest.TestCase):
 def setUp(self):
  self.item=FundingOpportunity("f1","Global Brain Research Award","Example Foundation","https://funder.example/grant",
   ("PK","GB"),("university","research_institute"),("cognitive neuroscience","mental health"),"2099-06-30","USD",
   100000,500000,"open","2099-01-01")
  self.applicant=ApplicantProfile("PK","university",("cognitive neuroscience",),"early career")
 def test_valid_opportunity(self): self.assertEqual(validate_opportunity(self.item),[])
 def test_rejects_insecure_url_and_bad_range(self):
  bad=replace(self.item,source_url="http://example.org",amount_min_minor_units=900,amount_max_minor_units=10)
  self.assertGreaterEqual(len(validate_opportunity(bad)),2)
 def test_eligibility_match(self):
  result=eligibility_match(self.item,self.applicant)
  self.assertTrue(result["eligible"]); self.assertEqual(result["match_score"],100)
 def test_country_and_domain_mismatch(self):
  result=eligibility_match(self.item,ApplicantProfile("US","university",("physics",)))
  self.assertFalse(result["eligible"]); self.assertEqual(result["match_score"],33)
 def test_unverified_never_claims_eligible(self):
  result=eligibility_match(replace(self.item,status="unverified"),self.applicant)
  self.assertFalse(result["eligible"])
 def test_search_filters(self):
  second=replace(self.item,opportunity_id="f2",country_codes=("US",),research_domains=("physics",))
  self.assertEqual([x.opportunity_id for x in search_opportunities([self.item,second],country_code="PK",domain="cognitive neuroscience")],["f1"])
 def test_application_requires_known_opportunity(self):
  record=OpportunityApplication("f1","researcher-1","drafting","2099-06-20")
  self.assertEqual(validate_application(record,{"f1"}),[])
  self.assertTrue(validate_application(replace(record,opportunity_id="missing"),{"f1"}))
 def test_deadline_state(self):
  self.assertEqual(deadline_status(self.item),"upcoming")
  self.assertEqual(deadline_status(replace(self.item,status="closed")),"closed")

if __name__=="__main__": unittest.main()
