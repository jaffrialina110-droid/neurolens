import unittest

from modules.country_payout_rules import (
    CountryPayoutPolicy,
    evaluate_payout_eligibility,
)


class CountryPayoutRulesTests(unittest.TestCase):
    def setUp(self):
        self.policy = CountryPayoutPolicy(
            country_code="PK",
            currency="PKR",
            minimum_payout_minor=500000,
            payout_frequency="Monthly",
            provider_enabled=True,
            tax_review_required=True,
        )
        self.checks = {
            "identity_verified": True,
            "licence_verified": True,
            "provider_country_supported": True,
            "tax_review_complete": True,
            "sanctions_screen_clear": True,
        }

    def test_all_checks_pass_without_initiating_transfer(self):
        result = evaluate_payout_eligibility(self.policy, 500000, **self.checks)
        self.assertTrue(result["eligible"])
        self.assertEqual(result["status"], "eligible_for_review")
        self.assertFalse(result["transfer_initiated"])

    def test_provider_not_enabled_fails_closed(self):
        policy = CountryPayoutPolicy("PK", "PKR", 500000, "Monthly")
        result = evaluate_payout_eligibility(policy, 900000, **self.checks)
        self.assertFalse(result["eligible"])
        self.assertIn("payout provider not enabled for this country", result["blockers"])

    def test_unverified_licence_blocks_payout(self):
        checks = dict(self.checks, licence_verified=False)
        result = evaluate_payout_eligibility(self.policy, 900000, **checks)
        self.assertFalse(result["eligible"])
        self.assertIn("professional licence not verified", result["blockers"])

    def test_dispute_hold_blocks_payout(self):
        result = evaluate_payout_eligibility(
            self.policy, 900000, dispute_hold=True, **self.checks
        )
        self.assertFalse(result["eligible"])
        self.assertIn("transaction is under dispute hold", result["blockers"])

    def test_below_minimum_blocks_payout(self):
        result = evaluate_payout_eligibility(self.policy, 499999, **self.checks)
        self.assertFalse(result["eligible"])
        self.assertIn("below minimum payout threshold", result["blockers"])

    def test_invalid_amount_is_rejected(self):
        for amount in (-1, 10.5, True):
            with self.subTest(amount=amount), self.assertRaises(ValueError):
                evaluate_payout_eligibility(self.policy, amount, **self.checks)


if __name__ == "__main__":
    unittest.main()
