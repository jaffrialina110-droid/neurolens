import unittest
from dataclasses import replace
from modules.research_team_workspace import (
 ResearchTeamMember,TeamProject,ResearchTask,ContributionRecord,
 validate_team_member,validate_team_project,validate_task,validate_contribution,project_workspace_summary,
)
class ResearchTeamWorkspaceTests(unittest.TestCase):
 def setUp(self):
  self.pi=ResearchTeamMember("PI","Lead","principal_investigator",True,True)
  self.analyst=ResearchTeamMember("A1","Analyst","analyst",True,True)
  self.project=TeamProject("P1","Attention and learning study","PI",("PK","GB"),"cognitive neuroscience","active","approved",True,("PI","A1"))
  self.task=ResearchTask("T1","P1","Analyze anonymized task data","A1","PI","2027-03-01",required_role="analyst")
  self.contribution=ContributionRecord("C1","P1","A1","analysis","Completed descriptive analysis","internal-record-1",True,True)
 def test_valid_member(self): self.assertEqual(validate_team_member(self.analyst),[])
 def test_member_requires_verified_identity_and_consent_for_assignment(self):
  bad=replace(self.analyst,identity_verified=False)
  self.assertTrue(validate_task(self.task,self.project,[self.pi,bad]))
 def test_active_project_requires_ethics_and_data_plan(self):
  self.assertTrue(validate_team_project(replace(self.project,ethics_status="pending")))
  self.assertTrue(validate_team_project(replace(self.project,data_management_plan=False)))
 def test_project_country_codes_are_validated(self): self.assertTrue(validate_team_project(replace(self.project,country_codes=("Pakistan",))))
 def test_valid_task(self): self.assertEqual(validate_task(self.task,self.project,[self.pi,self.analyst]),[])
 def test_task_assignee_must_be_project_member(self):
  self.assertTrue(validate_task(replace(self.task,assignee_id="OUTSIDE"),self.project,[self.pi,self.analyst]))
 def test_task_role_must_match(self):
  self.assertTrue(validate_task(replace(self.task,required_role="data_manager"),self.project,[self.pi,self.analyst]))
 def test_contribution_requires_member_confirmation(self):
  self.assertTrue(validate_contribution(replace(self.contribution,confirmed_by_contributor=False),self.project,[self.pi,self.analyst]))
 def test_contribution_requires_project_member(self):
  self.assertTrue(validate_contribution(replace(self.contribution,member_id="OUTSIDE"),self.project,[self.pi,self.analyst]))
 def test_summary_counts_are_scoped_and_demo_excluded(self):
  demo=replace(self.task,task_id="D",demo_record=True)
  result=project_workspace_summary(self.project,[self.task,demo],[self.contribution])
  self.assertEqual(result["task_count"],1)
  self.assertEqual(result["contribution_count"],1)
if __name__=="__main__": unittest.main()
