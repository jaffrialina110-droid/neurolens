import unittest
from dataclasses import replace
from datetime import date
from modules.research_funding_monitor import (
 ProjectMilestone,ProjectRisk,FundingSnapshot,PerformanceEvidence,
 validate_milestone,validate_risk,validate_funding_snapshot,validate_performance_evidence,
 project_performance_summary,
)
class ResearchFundingMonitorTests(unittest.TestCase):
 def setUp(self):
  self.m=ProjectMilestone("M1","P1","Protocol approved","PI","2027-02-01","completed",100,"protocol-v2")
  self.r=ProjectRisk("R1","P1","recruitment","Recruitment may be delayed",3,4,"Add partner sites","PI")
  self.f=FundingSnapshot("G1","P1","USD",1000000,700000,250000,"2027-03-01","documented")
  self.e=PerformanceEvidence("E1","P1","participants_enrolled",20,"2026-12-01","2026-12-31","report-v1","documented")
 def test_valid_milestone(self): self.assertEqual(validate_milestone(self.m),[])
 def test_completed_milestone_requires_full_completion(self): self.assertTrue(validate_milestone(replace(self.m,completion_percent=90)))
 def test_milestone_due_date_required(self): self.assertTrue(validate_milestone(replace(self.m,due_date="bad")))
 def test_valid_risk(self): self.assertEqual(validate_risk(self.r),[])
 def test_risk_scale_is_bounded(self): self.assertTrue(validate_risk(replace(self.r,impact=8)))
 def test_valid_funding_snapshot(self): self.assertEqual(validate_funding_snapshot(self.f),[])
 def test_spend_cannot_exceed_commitment(self): self.assertTrue(validate_funding_snapshot(replace(self.f,spent_minor_units=800000)))
 def test_commitments_cannot_exceed_award(self): self.assertTrue(validate_funding_snapshot(replace(self.f,committed_minor_units=1100000)))
 def test_valid_performance_evidence(self): self.assertEqual(validate_performance_evidence(self.e),[])
 def test_reversed_evidence_period_rejected(self): self.assertTrue(validate_performance_evidence(replace(self.e,period_start="2027-01-01",period_end="2026-01-01")))
 def test_summary_excludes_demo_records(self):
  demo=replace(self.m,milestone_id="DEMO",demo_record=True)
  summary=project_performance_summary("P1",[self.m,demo],[self.r],[self.f],[self.e],today=date(2027,1,2))
  self.assertEqual(summary["milestone_count"],1)
  self.assertEqual(summary["completed_milestones"],1)
  self.assertEqual(summary["funding"][0]["utilization_percent"],25.0)
  self.assertEqual(summary["evidence_by_state"]["documented"],1)
 def test_summary_flags_overdue_milestones_and_risks(self):
  delayed=replace(self.m,status="in_progress",completion_percent=50,due_date="2026-12-20")
  summary=project_performance_summary("P1",[delayed],[self.r],[],[],today=date(2027,1,2))
  self.assertEqual(summary["overdue_milestone_ids"],["M1"])
  self.assertEqual(summary["open_risk_count"],1)
if __name__=="__main__": unittest.main()
