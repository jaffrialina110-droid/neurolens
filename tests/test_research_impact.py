import unittest
from modules.research_impact import (ResearchOutput,ImpactMetric,CollaborationOutcome,
 validate_output,validate_metric,validate_collaboration,summarize_impact)

class ResearchImpactTests(unittest.TestCase):
 def test_output_valid_and_bad_url(self):
  x=ResearchOutput("o1","p1","Paper","publication","2026-01-02","https://example.org/paper","10.1234/abc","documented")
  self.assertEqual(validate_output(x),[])
  self.assertTrue(validate_output(ResearchOutput("o2","p1","x","publication","2026-01-02","http://bad")))
 def test_output_rejects_invalid_type_date(self):
  self.assertTrue(validate_output(ResearchOutput("o","p","x","unknown","y")))
 def test_metric_valid(self):
  x=ImpactMetric("p","citations",12,"2026-01-01","2026-12-01","https://example.org/metrics","documented")
  self.assertEqual(validate_metric(x),[])
 def test_metric_rejects_negative_and_reversed_period(self):
  x=ImpactMetric("p","views",-2,"2026-12-01","2026-01-01","https://example.org")
  self.assertTrue(validate_metric(x))
 def test_collaboration_requires_consent_boolean(self):
  x=CollaborationOutcome("p","PK","University","Joint workshop","2026-12-01",True)
  self.assertEqual(validate_collaboration(x),[])
  self.assertTrue(validate_collaboration(CollaborationOutcome("p","PK","U","Outcome","bad","yes")))
 def test_summary_separates_evidence(self):
  o=ResearchOutput("o","p","Paper","publication","2026-01-01")
  m1=ImpactMetric("p","citations",5,"2026-01-01","2026-12-01","https://example.org","self_reported")
  m2=ImpactMetric("p","training",2,"2026-01-01","2026-12-01","https://example.org","documented")
  c=CollaborationOutcome("p","PK","Lab","Study","2026-02-01",False)
  s=summarize_impact([o],[m1,m2],[c],"p")
  self.assertEqual(s["outputs_by_type"]["publication"],1)
  self.assertEqual(s["documented_metric_count"],1)
  self.assertEqual(s["public_collaborations"],[])
 def test_summary_excludes_invalid_records(self):
  s=summarize_impact([ResearchOutput("","","","bad","x")],[],[],"p")
  self.assertEqual(sum(s["outputs_by_type"].values()),0)

if __name__=="__main__": unittest.main()
