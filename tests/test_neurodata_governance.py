import unittest
from dataclasses import replace
from modules.neurodata_governance import DataAsset,GovernanceReview,validate_asset,validate_review,analytics_access_decision,public_asset_catalogue

class NeuroDataGovernanceTests(unittest.TestCase):
 def setUp(self):
  self.asset=DataAsset("d1","Aggregated attention task data","task_observation","PK","research","coded","aggregation","aggregate","data_manager","https://example.org/dataset")
  self.review=GovernanceReview("d1","Approved project consent","approved","Documented lawful basis","retention-v2",True,True,"data protection reviewer","approved")
 def test_valid_asset_and_review(self):
  self.assertEqual(validate_asset(self.asset),[])
  self.assertEqual(validate_review(self.review),[])
 def test_rejects_http_source(self):
  self.assertTrue(validate_asset(replace(self.asset,source_url="http://example.org")))
 def test_aggregate_access_requires_transformation(self):
  self.assertTrue(validate_asset(replace(self.asset,transformation="none")))
 def test_direct_identifier_row_level_is_blocked(self):
  self.assertTrue(validate_asset(replace(self.asset,identifier_class="direct",access_level="approved_row_level")))
 def test_research_requires_ethics_determination(self):
  result=analytics_access_decision(self.asset,replace(self.review,ethics_status="not_assessed"))
  self.assertFalse(result["eligible_for_governed_review"])
 def test_review_must_match_asset_and_be_approved(self):
  self.assertFalse(analytics_access_decision(self.asset,replace(self.review,asset_id="other"))["eligible_for_governed_review"])
  self.assertFalse(analytics_access_decision(self.asset,replace(self.review,status="review"))["eligible_for_governed_review"])
 def test_privacy_reviews_required(self):
  self.assertTrue(validate_review(replace(self.review,disclosure_risk_review=False)))
 def test_catalogue_excludes_demo_and_non_metadata(self):
  self.assertEqual(public_asset_catalogue([self.asset]),())
  metadata=replace(self.asset,access_level="metadata_only")
  self.assertEqual(public_asset_catalogue([metadata]),(metadata,))
  self.assertEqual(public_asset_catalogue([replace(metadata,demo_record=True)]),())

if __name__=="__main__": unittest.main()
