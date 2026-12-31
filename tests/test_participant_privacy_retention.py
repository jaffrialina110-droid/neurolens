import unittest
from datetime import datetime, timezone, timedelta

from modules.participant_privacy_retention import (
    ParticipantRightsRequest, RetentionPolicy, RetentionRecord,
    decide_rights_request, deletion_eligibility, retention_expiry,
    retention_is_due, validate_retention_policy, validate_rights_request,
)


def policy(**changes):
    values = dict(policy_id="RP-1", jurisdiction="PK", data_category="research_response",
                  purpose="approved cognitive research", retention_days=365,
                  legal_basis="documented research governance", reviewed_by="reviewer-1",
                  effective_at_utc="2026-01-01T00:00:00+00:00")
    values.update(changes)
    return RetentionPolicy(**values)


def record(**changes):
    values = dict(record_id="R-1", participant_code="P-1", project_id="PR-1",
                  data_category="research_response", purpose="approved cognitive research",
                  created_at_utc="2026-01-01T00:00:00+00:00", policy_id="RP-1")
    values.update(changes)
    return RetentionRecord(**values)


def request(**changes):
    values = dict(request_id="DR-1", participant_code="P-1", project_id="PR-1",
                  request_type="access", requested_scope=("profile", "responses"),
                  received_at_utc="2026-12-01T00:00:00+00:00", identity_verified=True)
    values.update(changes)
    return ParticipantRightsRequest(**values)


class ParticipantPrivacyRetentionTests(unittest.TestCase):
    def test_valid_retention_policy(self):
        self.assertEqual(validate_retention_policy(policy()), [])

    def test_invalid_retention_days_rejected(self):
        self.assertTrue(validate_retention_policy(policy(retention_days=0)))

    def test_request_requires_known_type_and_scope(self):
        self.assertTrue(validate_rights_request(request(request_type="erase_everything")))
        self.assertTrue(validate_rights_request(request(requested_scope=())))

    def test_identity_required_before_decision(self):
        with self.assertRaises(ValueError):
            decide_rights_request(request(identity_verified=False), reviewer_id="reviewer",
                                  approved_scope=("profile",), rationale="Review",
                                  now=datetime.now(timezone.utc))

    def test_approved_scope_is_minimum_subset(self):
        with self.assertRaises(ValueError):
            decide_rights_request(request(), reviewer_id="reviewer",
                                  approved_scope=("profile", "all_records"),
                                  rationale="Review", now=datetime.now(timezone.utc))

    def test_decision_creates_audit_event(self):
        now = datetime(2026, 12, 31, tzinfo=timezone.utc)
        decision, event = decide_rights_request(
            request(), reviewer_id="reviewer", approved_scope=("profile",),
            rationale="Verified and limited", now=now)
        self.assertEqual(decision.status, "approved")
        self.assertEqual(event.event_type, "request_approved")
        self.assertEqual(event.actor_id, "reviewer")

    def test_deletion_blocked_by_legal_hold(self):
        with self.assertRaises(ValueError):
            decide_rights_request(
                request(request_type="deletion", requested_scope=("responses",), legal_hold=True),
                reviewer_id="reviewer", approved_scope=("responses",),
                rationale="Review", now=datetime.now(timezone.utc))

    def test_retention_expiry_uses_policy_days(self):
        self.assertEqual(retention_expiry(record(), policy()),
                         datetime(2027, 1, 1, tzinfo=timezone.utc))

    def test_retention_not_due_before_expiry(self):
        now = datetime(2026, 12, 31, tzinfo=timezone.utc)
        self.assertFalse(retention_is_due(record(), policy(), now=now))

    def test_retention_due_after_expiry(self):
        now = datetime(2027, 1, 2, tzinfo=timezone.utc)
        self.assertTrue(retention_is_due(record(), policy(), now=now))

    def test_legal_hold_and_demo_records_not_due(self):
        now = datetime(2027, 1, 2, tzinfo=timezone.utc)
        self.assertFalse(retention_is_due(record(legal_hold=True), policy(), now=now))
        self.assertFalse(retention_is_due(record(demo_record=True), policy(), now=now))

    def test_deletion_requires_due_date_and_no_hold(self):
        now = datetime(2027, 1, 2, tzinfo=timezone.utc)
        self.assertEqual(deletion_eligibility(
            record(), policy(), now=now, legal_hold_confirmed=False)[0], True)
        self.assertEqual(deletion_eligibility(
            record(), policy(), now=now, legal_hold_confirmed=True)[0], False)


if __name__ == "__main__":
    unittest.main()
