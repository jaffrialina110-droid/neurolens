import unittest
from dataclasses import replace
from modules.innovation_incubator import (InnovationProject,TeamMember,InnovationMilestone,RiskEntry,FundingApplication,
 validate_project,discoverable_projects,validate_team_member,accepted_team_members,validate_milestones,validate_risk,
 validate_funding_application,incubation_readiness)

class InnovationIncubatorTests(unittest.TestCase):
 def setUp(self):
  self.project=InnovationProject("p1","Cognition learning tool","A research-led learning prototype","cognitive_neuroscience","PK","idea","founder1",True,False,"Improve access to evidence-based cognitive learning","Adult learners","Literature review planned","https://example.org/project")
  self.member=TeamMember("u1","Example Founder","founder","Product concept and coordination",True)
  self.milestone=InnovationMilestone("m1","Complete discovery","2099-03-01","planned","Document user needs and evidence")
  self.risk=RiskEntry("r1","privacy","Potential collection of sensitive user information","Minimise collection and obtain consent","u1")
 def test_project_valid(self): self.assertEqual(validate_project(self.project),[])
 def test_discovery_requires_consent_and_non_demo(self):
  self.assertEqual(len(discoverable_projects([self.project])),1)
  self.assertEqual(discoverable_projects([replace(self.project,listing_consent=False)]),())
  self.assertEqual(discoverable_projects([replace(self.project,demo_record=True)]),())
 def test_team_member_acceptance(self):
  self.assertEqual(len(accepted_team_members([self.member])),1)
  self.assertEqual(accepted_team_members([replace(self.member,accepted=False)]),())
 def test_invalid_team_role(self): self.assertTrue(validate_team_member(replace(self.member,role="unknown")))
 def test_milestone_requires_date_and_criteria(self):
  self.assertEqual(validate_milestones([self.milestone]),[])
  self.assertTrue(validate_milestones([replace(self.milestone,target_date="bad")]))
 def test_risk_requires_owner_and_mitigation(self):
  self.assertEqual(validate_risk(self.risk),[])
  self.assertTrue(validate_risk(replace(self.risk,mitigation="")))
 def test_funding_uses_integer_minor_units_and_https(self):
  item=FundingApplication("a1","p1","Example Funder",250000,"USD","2099-05-01","Early-stage research startups","https://example.org/funding")
  self.assertEqual(validate_funding_application(item),[])
  self.assertTrue(validate_funding_application(replace(item,amount_minor=12.5)))
  self.assertTrue(validate_funding_application(replace(item,source_url="http://example.org")))
 def test_readiness_is_checklist_not_approval(self):
  result=incubation_readiness(self.project,[self.member],[self.milestone],[self.risk],"to_be_agreed")
  self.assertTrue(result["ready_for_internal_review"])
  self.assertIn("not investment",result["note"])
 def test_readiness_blocks_missing_team_and_risk(self):
  result=incubation_readiness(self.project,[],[self.milestone],[],"unknown")
  self.assertFalse(result["ready_for_internal_review"])

if __name__=="__main__": unittest.main()
