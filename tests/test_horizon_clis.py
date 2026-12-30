"""Tests for Horizon Contract 1 strategy and backtester CLIs."""

import csv
import tempfile
import unittest
from collections import defaultdict
from pathlib import Path

from backtester.main import run_backtest
from strategy.main import generate_weights


def _make_prices_csv(path: Path, n_days: int = 35) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["date", "ticker", "open", "high", "low", "close", "volume"])
        for t_idx, ticker in enumerate(["AAA", "BBB", "CCC", "DDD", "EEE", "FFF"]):
            for d in range(n_days):
                date = f"2025-01-{d + 1:02d}" if d < 31 else f"2025-02-{d - 30:02d}"
                px = 100.0 + (d * (0.5 + 0.2 * t_idx))
                w.writerow([date, ticker, f"{px:.2f}", f"{px + 1:.2f}", f"{px - 1:.2f}", f"{px + 0.2:.2f}", "1000"])


class TestHorizonContract1Clis(unittest.TestCase):
    def test_strategy_constraints_and_no_lookahead(self):
        with tempfile.TemporaryDirectory() as tmp:
            full_prices = Path(tmp) / "prices_full.csv"
            short_prices = Path(tmp) / "prices_short.csv"
            full_weights = Path(tmp) / "weights_full.csv"
            short_weights = Path(tmp) / "weights_short.csv"

            _make_prices_csv(full_prices, n_days=35)
            cutoff = "2025-01-25"
            with full_prices.open("r", encoding="utf-8") as src, short_prices.open("w", encoding="utf-8", newline="") as dst:
                r = csv.reader(src)
                w = csv.writer(dst)
                w.writerow(next(r))
                for row in r:
                    if row[0] <= cutoff:
                        w.writerow(row)

            generate_weights(full_prices, full_weights)
            generate_weights(short_prices, short_weights)

            sums = defaultdict(float)
            full_prefix = []
            with full_weights.open("r", encoding="utf-8") as fh:
                for row in csv.DictReader(fh):
                    wt = float(row["weight"])
                    self.assertGreaterEqual(wt, 0.0)
                    self.assertLessEqual(wt, 0.20 + 1e-9)
                    sums[row["date"]] += wt
                    if row["date"] <= cutoff:
                        full_prefix.append((row["date"], row["ticker"], row["weight"]))

            for d, total in sums.items():
                self.assertLessEqual(total, 1.0, msg=f"Day {d} exceeded 1.0 total weight")

            short_rows = []
            with short_weights.open("r", encoding="utf-8") as fh:
                for row in csv.DictReader(fh):
                    short_rows.append((row["date"], row["ticker"], row["weight"]))

            self.assertEqual(full_prefix, short_rows)

    def test_backtest_cli_writes_equity_curve(self):
        with tempfile.TemporaryDirectory() as tmp:
            prices = Path(tmp) / "prices.csv"
            weights = Path(tmp) / "weights.csv"
            equity = Path(tmp) / "equity.csv"

            _make_prices_csv(prices, n_days=30)
            generate_weights(prices, weights)
            days = run_backtest(prices, weights, initial_cash=100000.0, cost_rate=0.001, out_path=equity)
            self.assertEqual(days, 30)

            with equity.open("r", encoding="utf-8") as fh:
                rows = list(csv.DictReader(fh))
            self.assertEqual(len(rows), 30)
            self.assertAlmostEqual(float(rows[0]["equity"]), 100000.0, places=4)
            # In a steadily rising market, ending equity should exceed starting cash.
            self.assertGreater(float(rows[-1]["equity"]), 100000.0)


if __name__ == "__main__":
    unittest.main()
