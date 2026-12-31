import unittest
from datetime import datetime, timezone, timedelta

from modules.research_data_access_governance import (
    DatasetAccessRequest, access_is_current, decide_access,
    governance_blockers, validate_access_request,
)


def request(**changes):
    values = dict(
        request_id="AR-01", project_id="PR-01", dataset_id="DS-01",
        requester_id="researcher-01", requested_role="analyst",
        purpose="Analyse approved attention task outcomes",
        fields_requested=("participant_code", "accuracy"),
        consent_verified=True, ethics_approved=True,
        data_management_plan=True, status="pending", demo_record=False,
    )
    values.update(changes)
    return DatasetAccessRequest(**values)


class ResearchDataAccessGovernanceTests(unittest.TestCase):
    def test_valid_request(self):
        self.assertEqual(validate_access_request(request()), [])

    def test_invalid_role_rejected(self):
        self.assertTrue(validate_access_request(request(requested_role="superuser")))

    def test_missing_consent_blocks_access(self):
        self.assertTrue(any("consent" in x for x in governance_blockers(request(consent_verified=False))))

    def test_missing_ethics_approval_blocks_access(self):
        self.assertTrue(any("ethics" in x for x in governance_blockers(request(ethics_approved=False))))

    def test_missing_data_plan_blocks_access(self):
        self.assertTrue(any("data-management" in x for x in governance_blockers(request(data_management_plan=False))))

    def test_demo_record_cannot_be_approved(self):
        self.assertTrue(any("demo" in x for x in governance_blockers(request(demo_record=True))))

    def test_approved_fields_must_be_subset(self):
        with self.assertRaises(ValueError):
            decide_access(request(), reviewer_id="reviewer", approved_fields=("email",),
                          rationale="Need limited fields", now=datetime.now(timezone.utc))

    def test_access_is_time_limited_and_utc(self):
        now = datetime(2026, 12, 31, 10, tzinfo=timezone.utc)
        decision = decide_access(request(), reviewer_id="reviewer",
                                 approved_fields=("accuracy",), rationale="Minimum necessary",
                                 now=now, duration_days=10)
        self.assertEqual(decision.expires_at_utc, "2027-01-10T10:00:00+00:00")
        self.assertTrue(access_is_current(decision, now))
        self.assertFalse(access_is_current(decision, now + timedelta(days=10)))

    def test_naive_time_rejected(self):
        with self.assertRaises(ValueError):
            decide_access(request(), reviewer_id="reviewer", approved_fields=("accuracy",),
                          rationale="Review", now=datetime(2026, 1, 1))

    def test_only_pending_requests_can_be_decided(self):
        with self.assertRaises(ValueError):
            decide_access(request(status="approved"), reviewer_id="reviewer",
                          approved_fields=("accuracy",), rationale="Review",
                          now=datetime.now(timezone.utc))


if __name__ == "__main__":
    unittest.main()
