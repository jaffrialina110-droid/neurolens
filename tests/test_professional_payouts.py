import unittest

from modules.professional_payouts import calculate_professional_payout


class ProfessionalPayoutTests(unittest.TestCase):
    def test_payout_calculation_deducts_each_component(self):
        result = calculate_professional_payout(10000, 20, 300, 100, 50, 150)
        self.assertEqual(result["platform_fee_minor"], 2000)
        self.assertEqual(result["professional_net_minor"], 7400)
        self.assertEqual(result["status"], "Eligible")

    def test_disputed_payout_is_held(self):
        result = calculate_professional_payout(10000, 20, disputed=True)
        self.assertEqual(result["professional_net_minor"], 8000)
        self.assertEqual(result["status"], "On hold — dispute")

    def test_platform_fee_uses_half_up_rounding(self):
        result = calculate_professional_payout(5, 50)
        self.assertEqual(result["platform_fee_minor"], 3)
        self.assertEqual(result["professional_net_minor"], 2)

    def test_deductions_cannot_create_negative_payout(self):
        result = calculate_professional_payout(100, 20, gateway_fee_minor=1000)
        self.assertEqual(result["professional_net_minor"], 0)
        self.assertEqual(result["status"], "No payable balance")

    def test_invalid_money_values_are_rejected(self):
        for value in (-1, 1.25, True):
            with self.subTest(value=value), self.assertRaises(ValueError):
                calculate_professional_payout(1000, 20, gateway_fee_minor=value)

    def test_invalid_platform_share_is_rejected(self):
        for share in (-1, 101, 20.5, True):
            with self.subTest(share=share), self.assertRaises(ValueError):
                calculate_professional_payout(1000, share)


if __name__ == "__main__":
    unittest.main()
