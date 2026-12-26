import unittest
from decimal import Decimal
from datetime import date

from adjust_historical_prices import (
    calculate_factor,
    adjust_ohlcv,
    get_cumulative_factor
)


class TestCorporateActionFactors(unittest.TestCase):

    def test_bonus_1_1(self):
        action = {
            "action_type": "bonus",
            "ratio": "1:1"
        }
        self.assertEqual(
            calculate_factor(action),
            Decimal("2")
        )

    def test_bonus_1_3(self):
        action = {
            "action_type": "bonus",
            "ratio": "1:3"
        }
        self.assertEqual(
            calculate_factor(action),
            Decimal("1.333333333333333333333333333")
        )

    def test_bonus_1_5(self):
        action = {
            "action_type": "bonus",
            "ratio": "1:5"
        }
        self.assertEqual(
            calculate_factor(action),
            Decimal("1.2")
        )

    def test_split_10_2(self):
        action = {
            "action_type": "split",
            "ratio": "10:2"
        }
        self.assertEqual(
            calculate_factor(action),
            Decimal("5")
        )

    def test_split_10_5(self):
        action = {
            "action_type": "split",
            "ratio": "10:5"
        }
        self.assertEqual(
            calculate_factor(action),
            Decimal("2")
        )

    def test_invalid_ratio(self):
        action = {
            "action_type": "bonus",
            "ratio": "invalid"
        }
        with self.assertRaises(ValueError):
            calculate_factor(action)


class TestOHLCVAdjustment(unittest.TestCase):

    def setUp(self):
        self.raw_values = {
            "open": Decimal("100"),
            "high": Decimal("110"),
            "low": Decimal("90"),
            "close": Decimal("105")
        }

        self.raw_volume = Decimal("1000")

    def test_price_adjustment(self):
        adjusted, volume = adjust_ohlcv(
            self.raw_values,
            self.raw_volume,
            Decimal("2")
        )

        self.assertEqual(adjusted["open"], Decimal("50"))
        self.assertEqual(adjusted["high"], Decimal("55"))
        self.assertEqual(adjusted["low"], Decimal("45"))
        self.assertEqual(adjusted["close"], Decimal("52.5"))

    def test_volume_adjustment(self):
        adjusted, volume = adjust_ohlcv(
            self.raw_values,
            self.raw_volume,
            Decimal("2")
        )

        self.assertEqual(volume, Decimal("2000"))

    def test_fractional_factor(self):
        factor = Decimal("1.2")

        adjusted, volume = adjust_ohlcv(
            self.raw_values,
            self.raw_volume,
            factor
        )

        self.assertEqual(adjusted["open"], Decimal("100") / factor)
        self.assertEqual(volume, Decimal("1200"))

    def test_zero_factor_rejected(self):
        with self.assertRaises(ValueError):
            adjust_ohlcv(
                self.raw_values,
                self.raw_volume,
                Decimal("0")
            )

    def test_negative_volume_rejected(self):
        with self.assertRaises(ValueError):
            adjust_ohlcv(
                self.raw_values,
                Decimal("-100"),
                Decimal("2")
            )

class TestCorporateActionDates(unittest.TestCase):

    def setUp(self):
        self.actions = {
            "ASHOKLEY": [
                {
                    "ex_date": date(2025, 7, 16),
                    "factor": Decimal("2")
                }
            ]
        }

    def test_day_before_ex_date_adjusted(self):
        factor = get_cumulative_factor(
            "ASHOKLEY",
            date(2025, 7, 15),
            self.actions
        )
        self.assertEqual(factor, Decimal("2"))

    def test_ex_date_not_adjusted(self):
        factor = get_cumulative_factor(
            "ASHOKLEY",
            date(2025, 7, 16),
            self.actions
        )
        self.assertEqual(factor, Decimal("1"))

    def test_day_after_ex_date_not_adjusted(self):
        factor = get_cumulative_factor(
            "ASHOKLEY",
            date(2025, 7, 17),
            self.actions
        )
        self.assertEqual(factor, Decimal("1"))

    def test_multiple_actions_combined(self):
        actions = {
            "BAJFINANCE": [
                {
                    "ex_date": date(2025, 6, 16),
                    "factor": Decimal("5")
                },
                {
                    "ex_date": date(2025, 6, 16),
                    "factor": Decimal("2")
                }
            ]
        }

        factor = get_cumulative_factor(
            "BAJFINANCE",
            date(2025, 6, 15),
            actions
        )

        self.assertEqual(factor, Decimal("10"))

if __name__ == "__main__":
    unittest.main(verbosity=2)
