import unittest

from modules.professional_credentials import (
    CredentialRecord,
    credential_review_decision,
    transition_credential_status,
    validate_credential_record,
)


class ProfessionalCredentialTests(unittest.TestCase):
    def setUp(self):
        self.record = CredentialRecord(
            record_id="DEMO-01",
            display_name="Demo Specialist",
            country_code="PK",
            profession="Clinical Psychologist",
            credential_type="Professional licence",
            issuing_authority="Demo Authority",
            credential_reference="DEMO-REF-001",
            expiry_date="2027-06-30",
            status="in_review",
        )

    def test_valid_metadata_has_no_validation_errors(self):
        self.assertEqual(validate_credential_record(self.record), [])

    def test_invalid_country_and_date_are_rejected(self):
        record = CredentialRecord(
            "X", "Demo", "PAK", "Clinician", "Licence",
            "Authority", "REF", "30-06-2027", "submitted"
        )
        errors = validate_credential_record(record)
        self.assertIn("country_code must be a two-letter code", errors)
        self.assertIn("expiry_date must use YYYY-MM-DD format", errors)

    def test_review_gate_requires_all_checks_and_in_review_status(self):
        checks = dict(
            identity_checked=True,
            issuing_authority_checked=True,
            credential_authenticity_checked=True,
            jurisdiction_scope_checked=True,
            expiry_checked=True,
            reviewer_authorized=True,
        )
        result = credential_review_decision(self.record, **checks)
        self.assertTrue(result["can_mark_verified"])
        self.assertFalse(result["authenticity_verified_by_this_function"])

    def test_incomplete_review_is_blocked(self):
        result = credential_review_decision(
            self.record,
            identity_checked=True,
            issuing_authority_checked=False,
            credential_authenticity_checked=True,
            jurisdiction_scope_checked=True,
            expiry_checked=True,
            reviewer_authorized=True,
        )
        self.assertFalse(result["can_mark_verified"])
        self.assertIn("issuing authority check incomplete", result["blockers"])

    def test_transition_rules_reject_direct_verification_from_submitted(self):
        with self.assertRaises(ValueError):
            transition_credential_status("submitted", "verified")

    def test_transition_rules_allow_review_then_verified(self):
        self.assertEqual(transition_credential_status("submitted", "in_review"), "in_review")
        self.assertEqual(transition_credential_status("in_review", "verified"), "verified")


if __name__ == "__main__":
    unittest.main()
