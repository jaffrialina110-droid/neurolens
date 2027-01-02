import unittest
from dataclasses import replace
from modules.open_science_repository import (
 RepositoryAsset,ShareRequest,validate_repository_asset,
 controlled_access_decision,public_repository_catalogue,
)
class OpenScienceRepositoryTests(unittest.TestCase):
 def setUp(self):
  self.open_asset=RepositoryAsset("A1","Deidentified attention task dataset","dataset","PI-1","PK","Cognitive attention research","deidentified","open","valid","approved",True,True,"CC BY 4.0","https://repo.example.org/a1","documented")
  self.controlled=replace(self.open_asset,asset_id="A2",classification="controlled",sharing_mode="controlled",licence="",public_url="")
  self.request=ShareRequest("Q1","A2","R1","analyst","Replication analysis",("trial_value","task_version"),True,True,True,True)
 def test_valid_open_asset(self): self.assertEqual(validate_repository_asset(self.open_asset),[])
 def test_open_asset_requires_licence(self): self.assertTrue(validate_repository_asset(replace(self.open_asset,licence="")))
 def test_open_deidentified_asset_requires_review(self): self.assertTrue(validate_repository_asset(replace(self.open_asset,deidentification_review=False)))
 def test_open_asset_requires_https(self): self.assertTrue(validate_repository_asset(replace(self.open_asset,public_url="http://repo.example.org/a1")))
 def test_valid_controlled_request_goes_to_human_review(self):
  result=controlled_access_decision(self.controlled,self.request)
  self.assertTrue(result["eligible_for_human_review"])
  self.assertFalse(result["automatic_data_release"])
 def test_unverified_identity_blocks_request(self):
  self.assertFalse(controlled_access_decision(self.controlled,replace(self.request,identity_verified=False))["eligible_for_human_review"])
 def test_missing_confidentiality_blocks_request(self):
  self.assertFalse(controlled_access_decision(self.controlled,replace(self.request,confidentiality_agreement=False))["eligible_for_human_review"])
 def test_demo_asset_never_grants_access(self):
  result=controlled_access_decision(replace(self.controlled,demo_record=True),self.request)
  self.assertFalse(result["eligible_for_human_review"])
 def test_catalogue_excludes_demo_and_controlled_assets(self):
  items=public_repository_catalogue([self.open_asset,self.controlled,replace(self.open_asset,asset_id="D",demo_record=True)])
  self.assertEqual([x["asset_id"] for x in items],["A1"])
 def test_nonshareable_resource_cannot_have_public_url(self):
  asset=replace(self.open_asset,sharing_mode="not_shareable",public_url="https://repo.example.org/a1")
  self.assertTrue(validate_repository_asset(asset))
if __name__=="__main__": unittest.main()
