import unittest

from modules.revenue_dashboard import split_amount_minor


class RevenueDashboardTests(unittest.TestCase):
    def test_split_amount_uses_integer_minor_units(self):
        self.assertEqual(split_amount_minor(10001, 20), {
            "gross_minor": 10001,
            "platform_minor": 2000,
            "professional_minor": 8001,
        })

    def test_split_amount_rounds_half_up(self):
        self.assertEqual(split_amount_minor(5, 50)["platform_minor"], 3)

    def test_invalid_gross_amount_is_rejected(self):
        for gross in (-1, 1.5, True):
            with self.subTest(gross=gross), self.assertRaises(ValueError):
                split_amount_minor(gross, 20)

    def test_invalid_percentage_is_rejected(self):
        for percent in (-1, 101, 20.5, True):
            with self.subTest(percent=percent), self.assertRaises(ValueError):
                split_amount_minor(100, percent)


if __name__ == "__main__":
    unittest.main()
