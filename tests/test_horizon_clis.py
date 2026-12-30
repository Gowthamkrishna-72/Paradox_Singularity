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

    def test_backtest_bt04_gap_open_exact_math(self):
        """Matches evaluator BT-04: 5% open gap, fractional shares, cost charged on notional."""
        with tempfile.TemporaryDirectory() as tmp:
            prices = Path(tmp) / "prices.csv"
            weights = Path(tmp) / "weights.csv"
            out = Path(tmp) / "equity.csv"

            # Day 1: close=100; Day 2: open=105 (+5% gap), close=100.
            with prices.open("w", encoding="utf-8-sig", newline="\r\n") as fh:
                w = csv.writer(fh)
                w.writerow(["date", "ticker", "open", "high", "low", "close", "volume"])
                w.writerow(["2024-01-01", "AAA", "100", "100", "100", "100", "1000"])
                w.writerow(["2024-01-02", "AAA", "105", "105", "100", "100", "1000"])

            # Unsorted weights with BOM + CRLF, weight 1.0 on day 1.
            with weights.open("w", encoding="utf-8-sig", newline="\r\n") as fh:
                w = csv.writer(fh)
                w.writerow(["date", "ticker", "weight"])
                w.writerow(["2024-01-01", "AAA", "1.0"])

            run_backtest(prices, weights, initial_cash=1_000_000.0, cost_rate=0.001, out_path=out)
            with out.open("r", encoding="utf-8") as fh:
                rows = list(csv.DictReader(fh))
            self.assertAlmostEqual(float(rows[0]["equity"]), 1_000_000.0, places=4)
            # 1_000_000 / 1.05 - 1_000 = 951_380.95238...
            self.assertAlmostEqual(float(rows[1]["equity"]), 951380.9524, places=4)

    def test_backtest_drift_and_omitted_ticker_sold(self):
        with tempfile.TemporaryDirectory() as tmp:
            prices = Path(tmp) / "prices.csv"
            weights = Path(tmp) / "weights.csv"
            out = Path(tmp) / "equity.csv"

            with prices.open("w", encoding="utf-8", newline="") as fh:
                w = csv.writer(fh)
                w.writerow(["date", "ticker", "open", "high", "low", "close", "volume"])
                w.writerow(["2024-01-01", "AAA", "100", "100", "100", "100", "1000"])
                w.writerow(["2024-01-02", "AAA", "100", "100", "100", "100", "1000"])
                w.writerow(["2024-01-03", "AAA", "100", "100", "100", "100", "1000"])
                w.writerow(["2024-01-04", "AAA", "100", "100", "100", "100", "1000"])

            # Day 1: buy 100%; Day 2: omitted (drift); Day 3: weight 0 (sell on Day 4 open).
            with weights.open("w", encoding="utf-8", newline="") as fh:
                w = csv.writer(fh)
                w.writerow(["date", "ticker", "weight"])
                w.writerow(["2024-01-01", "AAA", "1.0"])
                w.writerow(["2024-01-03", "AAA", "0.0"])

            run_backtest(prices, weights, initial_cash=1000.0, cost_rate=0.001, out_path=out)
            with out.open("r", encoding="utf-8") as fh:
                rows = list(csv.DictReader(fh))
            # Day 2 buys 10 shares -> fee 1.00 -> eq 999.00
            self.assertAlmostEqual(float(rows[1]["equity"]), 999.00, places=4)
            # Day 3 no rebalance -> eq stays 999.00 (no extra fee!)
            self.assertAlmostEqual(float(rows[2]["equity"]), 999.00, places=4)
            # Day 4 sells 10 shares -> fee 1.00 -> eq 998.00
            self.assertAlmostEqual(float(rows[3]["equity"]), 998.00, places=4)

    def test_backtest_bt12_weight_before_first_trading_day(self):
        """R9: a weight dated before the first trading day executes at the first trading open."""
        with tempfile.TemporaryDirectory() as tmp:
            prices = Path(tmp) / "prices.csv"
            weights = Path(tmp) / "weights.csv"
            out = Path(tmp) / "equity.csv"

            with prices.open("w", encoding="utf-8", newline="") as fh:
                w = csv.writer(fh)
                w.writerow(["date", "ticker", "open", "high", "low", "close", "volume"])
                w.writerow(["2024-01-02", "AAA", "100", "100", "100", "110", "1000"])

            with weights.open("w", encoding="utf-8", newline="") as fh:
                w = csv.writer(fh)
                w.writerow(["date", "ticker", "weight"])
                w.writerow(["2024-01-01", "AAA", "1.0"])

            run_backtest(prices, weights, initial_cash=1000.0, cost_rate=0.001, out_path=out)
            with out.open("r", encoding="utf-8") as fh:
                rows = list(csv.DictReader(fh))
            # Buy 10 at 100 (fee 1.00), close at 110 -> 1100 - 1 = 1099.00
            self.assertAlmostEqual(float(rows[0]["equity"]), 1099.00, places=4)

    def test_backtest_bt09_missing_bar_last_close_marking(self):
        """R7: held ticker missing on a day is skipped and marked at last close."""
        with tempfile.TemporaryDirectory() as tmp:
            prices = Path(tmp) / "prices.csv"
            weights = Path(tmp) / "weights.csv"
            out = Path(tmp) / "equity.csv"

            with prices.open("w", encoding="utf-8", newline="") as fh:
                w = csv.writer(fh)
                w.writerow(["date", "ticker", "open", "high", "low", "close", "volume"])
                w.writerow(["2024-01-01", "AAA", "100", "100", "100", "100", "1000"])
                w.writerow(["2024-01-02", "AAA", "100", "100", "100", "100", "1000"])
                w.writerow(["2024-01-03", "BBB", "50", "50", "50", "50", "1000"])  # AAA missing!

            with weights.open("w", encoding="utf-8", newline="") as fh:
                w = csv.writer(fh)
                w.writerow(["date", "ticker", "weight"])
                w.writerow(["2024-01-01", "AAA", "1.0"])

            run_backtest(prices, weights, initial_cash=1000.0, cost_rate=0.001, out_path=out)
            with out.open("r", encoding="utf-8") as fh:
                rows = list(csv.DictReader(fh))
            self.assertAlmostEqual(float(rows[1]["equity"]), 999.00, places=4)
            self.assertAlmostEqual(float(rows[2]["equity"]), 999.00, places=4)

    def test_backtest_bt09_missing_held_ticker_excluded_from_v(self):
        """R4 with R7 clarified: held ticker missing on rebalance day is left out of V."""
        with tempfile.TemporaryDirectory() as tmp:
            prices = Path(tmp) / "prices.csv"
            weights = Path(tmp) / "weights.csv"
            out = Path(tmp) / "equity.csv"

            with prices.open("w", encoding="utf-8", newline="") as fh:
                w = csv.writer(fh)
                w.writerow(["date", "ticker", "open", "high", "low", "close", "volume"])
                w.writerow(["2024-01-01", "AAA", "100", "100", "100", "100", "1000"])
                w.writerow(["2024-01-01", "BBB", "50", "50", "50", "50", "1000"])
                w.writerow(["2024-01-02", "AAA", "100", "100", "100", "100", "1000"])
                w.writerow(["2024-01-02", "BBB", "50", "50", "50", "50", "1000"])
                # Day 3: AAA is halted (missing), BBB is present.
                w.writerow(["2024-01-03", "BBB", "50", "50", "50", "50", "1000"])

            with weights.open("w", encoding="utf-8", newline="") as fh:
                w = csv.writer(fh)
                w.writerow(["date", "ticker", "weight"])
                w.writerow(["2024-01-01", "AAA", "0.5"])  # Buy 5 AAA @ 100 -> cash = 499.5
                w.writerow(["2024-01-02", "BBB", "1.0"])  # Day 3: AAA omitted from V -> V = 499.5

            run_backtest(prices, weights, initial_cash=1000.0, cost_rate=0.001, out_path=out)
            with out.open("r", encoding="utf-8") as fh:
                rows = list(csv.DictReader(fh))
            # Day 3: AAA skipped (5 sh * 100 last close = 500); BBB buys 499.5/50 (fee 0.4995) -> eq = 999.0005
            self.assertAlmostEqual(float(rows[2]["equity"]), 999.0005, places=4)


if __name__ == "__main__":
    unittest.main()
