import sys
import unittest
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "data" / "scripts"))
from corporate_actions_engine import calculate_action_factor


class TestCorporateActionsEngine(unittest.TestCase):
    def test_bonus_and_split(self):
        self.assertEqual(calculate_action_factor("bonus", "1:2"), Decimal("1.5"))
        self.assertEqual(calculate_action_factor("split", "10:2"), Decimal("5"))

    def test_rights_terp(self):
        # 1:4 rights at 100 when cum_price is 150 -> TERP = (4*150 + 1*100)/5 = 140
        factor = calculate_action_factor("rights", "1:4", cum_price=Decimal("150"), subscription_price=Decimal("100"))
        self.assertAlmostEqual(float(factor), 150.0 / 140.0, places=8)

    def test_dividend_price_vs_total_return(self):
        self.assertEqual(
            calculate_action_factor("dividend", cum_price=Decimal("100"), dividend_amount=Decimal("5"), total_return=False),
            Decimal("1"),
        )
        tr_factor = calculate_action_factor(
            "dividend", cum_price=Decimal("100"), dividend_amount=Decimal("5"), total_return=True
        )
        self.assertAlmostEqual(float(tr_factor), 100.0 / 95.0, places=8)


if __name__ == "__main__":
    unittest.main()
