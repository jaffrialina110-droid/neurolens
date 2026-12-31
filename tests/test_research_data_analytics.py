import unittest
from modules.research_data_analytics import validate_data_dictionary,validate_record,clean_records,descriptive_summary,group_summary,analysis_report

class ResearchDataAnalyticsTests(unittest.TestCase):
 def dictionary(self,**kw):
  d={"measure_id":"att-01","label":"Attention task accuracy","domain":"attention","unit":"percent","evidence_type":"task_observation","version":"1.0","minimum":0,"maximum":100};d.update(kw);return d
 def record(self,**kw):
  d={"participant_code":"P-001","measure_id":"att-01","value":82,"evidence_type":"task_observation","consent_confirmed":True};d.update(kw);return d
 def test_dictionary_valid(self): self.assertEqual(validate_data_dictionary(self.dictionary()),[])
 def test_dictionary_range_invalid(self): self.assertTrue(validate_data_dictionary(self.dictionary(minimum=90,maximum=10)))
 def test_record_valid(self): self.assertEqual(validate_record(self.record(),self.dictionary()),[])
 def test_direct_identifiers_rejected(self): self.assertTrue(any("identifiers" in e for e in validate_record(self.record(email="a@example.com"),self.dictionary())))
 def test_unconfirmed_consent_rejected(self): self.assertTrue(any("consent" in e.lower() for e in validate_record(self.record(consent_confirmed=False),self.dictionary())))
 def test_out_of_range_rejected(self): self.assertTrue(any("below" in e for e in validate_record(self.record(value=-1),self.dictionary())))
 def test_clean_separates_valid_and_rejected(self):
  r=clean_records([self.record(),self.record(value=120)],self.dictionary());self.assertEqual(len(r["valid_records"]),1);self.assertEqual(len(r["rejected_records"]),1)
 def test_descriptive_statistics(self):
  s=descriptive_summary([1,2,3,4]);self.assertEqual(s["n"],4);self.assertEqual(s["mean"],2.5);self.assertEqual(s["median"],2.5)
 def test_empty_summary(self): self.assertIsNone(descriptive_summary([])["mean"])
 def test_group_summary(self):
  rows=[self.record(value=10),self.record(value=20)];self.assertEqual(group_summary(rows)["task_observation"]["n"],2)
 def test_report_contains_limitations(self):
  r=analysis_report([self.record()],self.dictionary());self.assertEqual(r["valid_n"],1);self.assertTrue(r["limitations"])
if __name__=="__main__": unittest.main()
