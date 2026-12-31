import unittest
from dataclasses import replace
from modules.international_partnerships import (InstitutionProfile,PartnershipProposal,PartnershipAgreement,
 validate_institution,public_institutions,search_institutions,validate_proposal,governance_readiness,validate_agreement)

class InternationalPartnershipTests(unittest.TestCase):
 def setUp(self):
  self.a=InstitutionProfile("i1","Example University","university","PK","https://uni.example",("cognitive neuroscience",),"research office","verified",True)
  self.b=InstitutionProfile("i2","Example Institute","research_institute","GB","https://inst.example",("mental health",),"partnership office","verified",True)
  self.p=PartnershipProposal("p1","i1",("i2",),"Cross-border cognition study","Joint observational research",("cognitive neuroscience",),("lead site","analysis"),"joint grant",tuple(sorted({"scope","roles","authorship","intellectual_property","funding","ethics","data_governance","publication","dispute_resolution","exit_terms"}))),True,"proposed","2099-01-01")
 def test_institution_validation(self): self.assertEqual(validate_institution(self.a),[])
 def test_public_directory_requires_consent_verification_and_non_demo(self):
  hidden=replace(self.a,listing_consent=False)
  demo=replace(self.b,demo_record=True)
  self.assertEqual(public_institutions([hidden,demo]),())
  self.assertEqual(len(public_institutions([self.a])),1)
 def test_search_filters(self):
  self.assertEqual([x.institution_id for x in search_institutions([self.a,self.b],country_code="pk")],["i1"])
 def test_invalid_institution_url(self): self.assertTrue(validate_institution(replace(self.a,website="http://uni.example")))
 def test_proposal_validates_known_partners(self): self.assertEqual(validate_proposal(self.p,{"i1","i2"}),[])
 def test_proposal_rejects_lead_as_partner(self):
  self.assertTrue(validate_proposal(replace(self.p,partner_institution_ids=("i1",)),{"i1","i2"}))
 def test_governance_checklist(self):
  self.assertTrue(governance_readiness(self.p)["ready_for_review"])
  self.assertFalse(governance_readiness(replace(self.p,governance_items=()))["ready_for_review"])
 def test_agreement_requires_all_acceptances(self):
  ag=PartnershipAgreement("a1","p1",1,"Terms summary","accepted",("i1",),("i1","i2"),"2099-01-01","2100-01-01")
  self.assertTrue(validate_agreement(ag,{"p1"},{"i1","i2"}))
  self.assertEqual(validate_agreement(replace(ag,accepted_by=("i1","i2")),{"p1"},{"i1","i2"}),[])
 def test_agreement_date_order(self):
  ag=PartnershipAgreement("a1","p1",1,"Terms","draft",(),("i1",),"2100-01-01","2099-01-01")
  self.assertTrue(validate_agreement(ag,{"p1"},{"i1"}))

if __name__=="__main__": unittest.main()
