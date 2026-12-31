import unittest
from dataclasses import replace
from modules.career_accelerator import (MentorProfile,MentorshipRequest,CareerMilestone,CareerPlan,
 ResearchOpportunity,validate_mentor,public_mentors,validate_request,match_mentors,validate_career_plan,
 validate_opportunity,public_opportunities)

class CareerAcceleratorTests(unittest.TestCase):
 def setUp(self):
  self.mentor=MentorProfile("m1","Dr Example","GB",("cognitive neuroscience",),("English","Urdu"),("research_methods","publication"),("graduate","early_career"),"verified",True)
  self.request=MentorshipRequest("r1","learner1","PK","early_career",("Cognitive Neuroscience",),("research_methods",),("English",),"submitted",True)
 def test_valid_mentor(self): self.assertEqual(validate_mentor(self.mentor),[])
 def test_public_mentor_requires_consent_verification_and_non_demo(self):
  self.assertEqual(len(public_mentors([self.mentor])),1)
  self.assertEqual(public_mentors([replace(self.mentor,listing_consent=False)]),())
  self.assertEqual(public_mentors([replace(self.mentor,demo_record=True)]),())
 def test_request_requires_consent_before_submission(self):
  self.assertTrue(validate_request(replace(self.request,consent_to_share=False)))
  self.assertEqual(validate_request(self.request),[])
 def test_match_mentor_uses_expertise_support_and_language(self):
  result=match_mentors(self.request,[self.mentor])
  self.assertEqual(len(result),1); self.assertEqual(result[0]["score"],100)
 def test_unverified_mentor_is_not_matched(self):
  self.assertEqual(match_mentors(self.request,[replace(self.mentor,verification_status="pending_review")]),())
 def test_career_plan_requires_valid_milestones(self):
  plan=CareerPlan("p1","learner1","Research Associate","graduate",(CareerMilestone("ms1","Complete methods course","2099-03-01"),))
  self.assertEqual(validate_career_plan(plan),[])
  self.assertTrue(validate_career_plan(replace(plan,milestones=(CareerMilestone("ms1","Course","not-a-date"),))))
 def test_completed_plan_requires_completed_milestones(self):
  plan=CareerPlan("p1","l1","Researcher","graduate",(CareerMilestone("ms1","Project","2099-01-01"),),"completed")
  self.assertTrue(validate_career_plan(plan))
 def test_opportunity_source_and_deadline(self):
  item=ResearchOpportunity("o1","Research Internship","Example Lab","PK","internship","https://lab.example/opportunity","Graduate applicants","2099-04-01","open")
  self.assertEqual(validate_opportunity(item),[])
  self.assertTrue(validate_opportunity(replace(item,source_url="http://lab.example",deadline="bad")))
 def test_public_opportunities_excludes_unverified(self):
  item=ResearchOpportunity("o1","Research Internship","Example Lab","PK","internship","https://lab.example/opportunity","Graduate applicants","2099-04-01","open")
  self.assertEqual(len(public_opportunities([item,replace(item,opportunity_id="o2",status="unverified")])),1)

if __name__=="__main__": unittest.main()
