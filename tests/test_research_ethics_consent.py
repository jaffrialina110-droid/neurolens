import unittest
from datetime import datetime, timezone, timedelta

from modules.research_ethics_consent import (
    ConsentFormVersion, EthicsApproval, ParticipantConsent,
    consent_allows_purpose, ethics_approval_is_current, research_access_allowed,
    validate_consent_form, validate_ethics_approval, validate_participant_consent,
    withdraw_consent,
)


def form(**changes):
    values = dict(form_id="CF-1", version="2.0", project_id="PR-1",
                  purposes=("primary_study", "publication"),
                  effective_at_utc="2026-01-01T00:00:00+00:00")
    values.update(changes)
    return ConsentFormVersion(**values)


def consent(**changes):
    values = dict(consent_id="C-1", participant_code="P-001", project_id="PR-1",
                  form_id="CF-1", form_version="2.0",
                  granted_purposes=("primary_study",), status="given",
                  recorded_at_utc="2026-12-01T00:00:00+00:00")
    values.update(changes)
    return ParticipantConsent(**values)


def approval(**changes):
    values = dict(approval_id="EA-1", project_id="PR-1", country_code="PK",
                  committee_name="Institutional Ethics Committee",
                  protocol_version="1.0", status="approved", verified_by="reviewer-1",
                  verified_at_utc="2026-11-01T00:00:00+00:00",
                  expires_at_utc="2027-11-01T00:00:00+00:00",
                  institutional_reference="IEC/2026/001")
    values.update(changes)
    return EthicsApproval(**values)


class ResearchEthicsConsentTests(unittest.TestCase):
    def test_valid_ethics_approval(self):
        self.assertEqual(validate_ethics_approval(approval()), [])

    def test_approved_demo_or_missing_verification_rejected(self):
        self.assertTrue(validate_ethics_approval(approval(demo_record=True)))
        self.assertTrue(validate_ethics_approval(approval(verified_at_utc="")))

    def test_expired_or_wrong_protocol_approval_not_current(self):
        now = datetime(2026, 12, 31, tzinfo=timezone.utc)
        self.assertFalse(ethics_approval_is_current(
            approval(expires_at_utc="2026-12-01T00:00:00+00:00"),
            project_id="PR-1", protocol_version="1.0", now=now))
        self.assertFalse(ethics_approval_is_current(
            approval(), project_id="PR-1", protocol_version="2.0", now=now))

    def test_form_version_and_purposes_validated(self):
        self.assertEqual(validate_consent_form(form()), [])
        self.assertTrue(validate_consent_form(form(purposes=("unlisted",))))

    def test_consent_must_match_exact_form_version(self):
        self.assertTrue(validate_participant_consent(
            consent(form_version="1.0"), form()))

    def test_purpose_is_not_inferred(self):
        now = datetime(2026, 12, 31, tzinfo=timezone.utc)
        self.assertTrue(consent_allows_purpose(
            consent(), form(), purpose="primary_study", now=now))
        self.assertFalse(consent_allows_purpose(
            consent(), form(), purpose="publication", now=now))

    def test_withdrawal_blocks_future_purpose_access_and_creates_audit(self):
        now = datetime(2026, 12, 31, tzinfo=timezone.utc)
        updated, event = withdraw_consent(
            consent(), actor_id="participant-portal", occurred_at=now,
            rationale="Participant requested withdrawal")
        self.assertEqual(updated.status, "withdrawn")
        self.assertEqual(event.event_type, "consent_withdrawn")
        self.assertFalse(consent_allows_purpose(
            updated, form(), purpose="primary_study", now=now))

    def test_withdrawal_requires_actor_time_and_rationale(self):
        with self.assertRaises(ValueError):
            withdraw_consent(consent(), actor_id="", occurred_at=datetime.now(timezone.utc),
                             rationale="withdraw")
        with self.assertRaises(ValueError):
            withdraw_consent(consent(), actor_id="participant", occurred_at=datetime(2026, 1, 1),
                             rationale="withdraw")

    def test_withdrawal_is_not_repeatable(self):
        updated, _ = withdraw_consent(
            consent(), actor_id="participant", occurred_at=datetime.now(timezone.utc),
            rationale="withdraw")
        with self.assertRaises(ValueError):
            withdraw_consent(updated, actor_id="participant",
                             occurred_at=datetime.now(timezone.utc), rationale="again")

    def test_demo_consent_never_authorizes_research(self):
        now = datetime(2026, 12, 31, tzinfo=timezone.utc)
        self.assertFalse(consent_allows_purpose(
            consent(demo_record=True), form(), purpose="primary_study", now=now))

    def test_combined_access_requires_both_consent_and_ethics(self):
        now = datetime(2026, 12, 31, tzinfo=timezone.utc)
        self.assertTrue(research_access_allowed(
            consent=consent(), form=form(), purpose="primary_study",
            approval=approval(), protocol_version="1.0", now=now))
        withdrawn, _ = withdraw_consent(
            consent(), actor_id="participant", occurred_at=now, rationale="withdraw")
        self.assertFalse(research_access_allowed(
            consent=withdrawn, form=form(), purpose="primary_study",
            approval=approval(), protocol_version="1.0", now=now))
        self.assertFalse(research_access_allowed(
            consent=consent(), form=form(), purpose="primary_study",
            approval=approval(status="suspended"), protocol_version="1.0", now=now))


if __name__ == "__main__":
    unittest.main()
