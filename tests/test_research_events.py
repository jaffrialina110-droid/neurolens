import unittest
from dataclasses import replace
from modules.research_events import (ResearchEvent,EventRegistration,validate_event,public_events,
 search_events,validate_registration,event_schedule)

class ResearchEventsTests(unittest.TestCase):
 def setUp(self):
  self.event=ResearchEvent("e1","Global Cognitive Neuroscience Symposium","Example Society","symposium","hybrid","PK",
   "2099-06-10T09:00:00+05:00","2099-06-10T17:00:00+05:00","2099-06-01T23:59:00+05:00",
   "https://events.example/symposium",("cognitive neuroscience","consciousness"),"registration_open",
   "https://events.example/register","2099-01-01")
 def test_valid_event(self): self.assertEqual(validate_event(self.event),[])
 def test_rejects_naive_datetime(self): self.assertTrue(validate_event(replace(self.event,start_at="2099-06-10T09:00:00")))
 def test_rejects_end_before_start(self):
  self.assertTrue(validate_event(replace(self.event,end_at="2099-06-10T08:00:00+05:00")))
 def test_rejects_registration_deadline_after_start(self):
  self.assertTrue(validate_event(replace(self.event,registration_deadline="2099-06-11T00:00:00+05:00")))
 def test_rejects_insecure_urls(self):
  self.assertTrue(validate_event(replace(self.event,source_url="http://events.example")))
 def test_public_events_excludes_unverified(self):
  self.assertEqual(public_events([replace(self.event,status="unverified")]),())
  self.assertEqual(len(public_events([self.event])),1)
 def test_search_filters(self):
  second=replace(self.event,event_id="e2",country_code="GB",research_domains=("physics",))
  self.assertEqual([x.event_id for x in search_events([self.event,second],country_code="PK",domain="cognitive neuroscience")],["e1"])
 def test_registration_requires_known_event(self):
  record=EventRegistration("e1","participant-1","registered","2099-06-02T10:00:00+00:00")
  self.assertEqual(validate_registration(record,{"e1"}),[])
  self.assertTrue(validate_registration(replace(record,event_id="missing"),{"e1"}))
 def test_registration_rejects_unknown_status(self):
  self.assertTrue(validate_registration(EventRegistration("e1","p1","paid"),{"e1"}))
 def test_schedule_is_chronological(self):
  later=replace(self.event,event_id="e2",start_at="2099-07-10T09:00:00+05:00",end_at="2099-07-10T17:00:00+05:00",registration_deadline="2099-07-01T23:59:00+05:00")
  self.assertEqual([x.event_id for x in event_schedule([later,self.event])],["e1","e2"])

if __name__=="__main__": unittest.main()
