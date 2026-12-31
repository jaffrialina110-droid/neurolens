import unittest
from datetime import datetime, timezone

from modules.research_project_governance import (
    AgreementDecision, CollaborationAgreement, ConflictDeclaration,
    ContributionRecord, WithdrawalRequest, all_invitees_accepted,
    propose_agreement, record_agreement_decision, validate_agreement,
    validate_conflict_declaration, validate_contribution, validate_withdrawal,
)


class ResearchProjectGovernanceTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 31, 12, 0, tzinfo=timezone.utc)
        self.agreement = CollaborationAgreement(
            agreement_id="agr-1", project_id="proj-1", version=1,
            owner_researcher_id="r-owner",
            invited_researcher_ids=("r-2", "r-3"),
            responsibilities=(("r-owner", "Project coordination"),
                              ("r-2", "Literature review"),
                              ("r-3", "Data analysis")),
            contribution_types=("conceptualization", "methodology", "formal_analysis"),
            authorship_criteria="Based on substantive contribution and journal criteria",
            ip_option="project_ip_separate_agreement",
            data_access_boundary="Approved de-identified dataset only",
            confidentiality_scope="Unpublished project materials",
            conflict_disclosure_required=True, jurisdiction="PK",
        )

    def test_valid_agreement(self):
        self.assertEqual(validate_agreement(self.agreement), [])

    def test_proposal_sets_versioned_timestamp(self):
        proposed = propose_agreement(self.agreement, now=self.now)
        self.assertEqual(proposed.status, "proposed")
        self.assertTrue(proposed.created_at_utc.endswith("+00:00"))

    def test_invalid_responsibility_member_rejected(self):
        from dataclasses import replace
        invalid = replace(self.agreement, responsibilities=(("outsider", "Task"),))
        self.assertTrue(validate_agreement(invalid))

    def test_duplicate_invitee_rejected(self):
        from dataclasses import replace
        invalid = replace(self.agreement, invited_researcher_ids=("r-2", "r-2"))
        self.assertTrue(validate_agreement(invalid))

    def test_decision_only_for_invitee(self):
        proposed = propose_agreement(self.agreement, now=self.now)
        with self.assertRaisesRegex(ValueError, "invited"):
            record_agreement_decision(
                proposed, researcher_id="outsider", decision="accepted", now=self.now
            )

    def test_decision_is_version_bound(self):
        proposed = propose_agreement(self.agreement, now=self.now)
        decision = record_agreement_decision(
            proposed, researcher_id="r-2", decision="accepted", now=self.now
        )
        self.assertEqual(decision.agreement_version, 1)

    def test_all_invitees_must_accept_same_version(self):
        proposed = propose_agreement(self.agreement, now=self.now)
        decisions = [
            AgreementDecision("agr-1", "r-2", 1, "accepted", self.now.isoformat()),
            AgreementDecision("agr-1", "r-3", 0, "accepted", self.now.isoformat()),
        ]
        self.assertFalse(all_invitees_accepted(proposed, decisions))
        decisions[1] = AgreementDecision("agr-1", "r-3", 1, "accepted", self.now.isoformat())
        self.assertTrue(all_invitees_accepted(proposed, decisions))

    def test_conflict_declaration_requires_description(self):
        declaration = ConflictDeclaration("r-2", "proj-1", True, "")
        self.assertTrue(validate_conflict_declaration(declaration))

    def test_no_conflict_declaration_valid(self):
        declaration = ConflictDeclaration("r-2", "proj-1", False, "")
        self.assertEqual(validate_conflict_declaration(declaration), [])

    def test_contribution_record_validation(self):
        record = ContributionRecord(
            "r-2", "proj-1", "formal_analysis", "Statistical analysis",
            self.now.isoformat(), True,
        )
        self.assertEqual(validate_contribution(record), [])

    def test_withdrawal_requires_reason(self):
        request = WithdrawalRequest("r-2", "proj-1", "")
        self.assertTrue(validate_withdrawal(request))


if __name__ == "__main__":
    unittest.main()
