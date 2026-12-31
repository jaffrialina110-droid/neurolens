import unittest
from dataclasses import replace
from modules.grant_management import (GrantApplication,BudgetLine,GrantMilestone,FunderReport,
 validate_grant,validate_budget_line,budget_summary,validate_milestone,validate_funder_report)

class GrantManagementTests(unittest.TestCase):
 def setUp(self):
  self.grant=GrantApplication("g1","p1","Global Science Fund","Cognition project","USD",1000000,"2027-03-01","awarded")
 def test_grant_valid_and_status_guard(self):
  self.assertEqual(validate_grant(self.grant),[])
  self.assertTrue(validate_grant(replace(self.grant,status="unknown")))
 def test_grant_requires_nonnegative_integer_minor_units(self):
  self.assertTrue(validate_grant(replace(self.grant,requested_minor_units=12.5)))
  self.assertTrue(validate_grant(replace(self.grant,requested_minor_units=-1)))
 def test_budget_currency_and_parent_are_checked(self):
  line=BudgetLine("g1","travel","Conference",20000,"USD","approved")
  self.assertEqual(validate_budget_line(line,self.grant),[])
  self.assertTrue(validate_budget_line(replace(line,currency="EUR"),self.grant))
 def test_budget_summary_separates_approved_and_paid(self):
  lines=[BudgetLine("g1","staff","Research assistant",30000,"USD","approved"),
         BudgetLine("g1","travel","Conference",10000,"USD","paid")]
  result=budget_summary(self.grant,lines)
  self.assertEqual(result["approved_minor_units"],40000)
  self.assertEqual(result["paid_minor_units"],10000)
  self.assertFalse(result["over_budget"])
 def test_over_budget_flag(self):
  result=budget_summary(self.grant,[BudgetLine("g1","equipment","Lab",1100000,"USD","approved")])
  self.assertTrue(result["over_budget"])
 def test_milestone_date_and_state(self):
  self.assertEqual(validate_milestone(GrantMilestone("g1","Interim report","2027-05-01","pending")),[])
  self.assertTrue(validate_milestone(GrantMilestone("g1","Report","bad","pending")))
 def test_funder_report_validates_period_and_currency(self):
  report=FunderReport("g1","2027-01-01","2027-06-30","Progress and spending",40000,"USD",False)
  self.assertEqual(validate_funder_report(report,self.grant),[])
  self.assertTrue(validate_funder_report(replace(report,currency="PKR"),self.grant))
 def test_report_reversed_period_rejected(self):
  report=FunderReport("g1","2027-06-30","2027-01-01","Narrative",100,"USD")
  self.assertTrue(validate_funder_report(report,self.grant))

if __name__=="__main__": unittest.main()
