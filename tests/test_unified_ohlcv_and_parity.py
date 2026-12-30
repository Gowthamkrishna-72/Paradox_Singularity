"""Regression tests for unified OHLCV consolidation and Python/C++ backtester parity."""

import csv
import sys
import tempfile
import unittest
from pathlib import Path

from bots.risk_manager import RiskLimits
from bots.strategy_bots import SimulationRunner, SmaCrossoverBot
from data.scripts.build_unified_historical_ohlcv import consolidate_bhavcopy
from research.market_analysis import PriceBar
from research.signal_generator import mean_reversion_signals, sma_crossover_signals


def _write_csv(path: Path, fieldnames: list[str], rows: list[list[str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(fieldnames)
        w.writerows(rows)


class TestUnifiedOhlcvBuilder(unittest.TestCase):
    def test_merges_legacy_and_udiff_and_reports_issues(self):
        legacy_cols = ["SYMBOL", "SERIES", "OPEN", "HIGH", "LOW", "CLOSE", "TOTTRDQTY", "TIMESTAMP"]
        udiff_cols = [
            "TradDt", "TckrSymb", "SctySrs", "Sgmt",
            "OpnPric", "HghPric", "LwPric", "ClsPric", "TtlTradgVol",
        ]

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "raw"
            out = Path(tmp) / "out.csv"

            _write_csv(
                root / "a_legacy.csv",
                legacy_cols,
                [
                    ["RELIANCE", "EQ", "100", "110", "95", "105", "1000", "05-JUL-2024"],
                    ["RELIANCE", "BE", "100", "110", "95", "105", "500", "05-JUL-2024"],
                    ["BADROW", "EQ", "notanumber", "110", "95", "105", "500", "05-JUL-2024"],
                ],
            )
            _write_csv(
                root / "b_udiff.csv",
                udiff_cols,
                [
                    ["2024-07-08", "RELIANCE", "EQ", "CM", "106", "112", "104", "111", "2000"],
                    ["2024-07-08", "RELIANCE", "EQ", "FO", "106", "112", "104", "111", "9999"],
                ],
            )
            # Identical duplicate across files
            _write_csv(
                root / "c_legacy_dup.csv",
                legacy_cols,
                [["RELIANCE", "EQ", "100.00", "110.00", "95.00", "105.00", "1000", "05-JUL-2024"]],
            )
            # Unrecognized schema
            _write_csv(root / "d_unknown.csv", ["FOO", "BAR"], [["1", "2"]])

            report = consolidate_bhavcopy(root=root, output=out, backup_existing=False)
            self.assertEqual(report.files_processed_legacy, 2)
            self.assertEqual(report.files_processed_udiff, 1)
            self.assertEqual(len(report.files_skipped), 1)
            self.assertEqual(len(report.malformed_rows), 1)
            self.assertEqual(report.non_eq_rows_skipped, 2)
            self.assertEqual(report.identical_duplicates, 1)
            self.assertEqual(len(report.conflicting_duplicates), 0)
            self.assertEqual(report.unique_records, 2)
            self.assertEqual(report.first_date, "2024-07-05")
            self.assertEqual(report.last_date, "2024-07-08")
            self.assertEqual(report.records_by_year, {"2024": 2})

    def test_detects_conflicting_duplicate(self):
        legacy_cols = ["SYMBOL", "SERIES", "OPEN", "HIGH", "LOW", "CLOSE", "TOTTRDQTY", "TIMESTAMP"]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "raw"
            out = Path(tmp) / "out.csv"
            _write_csv(
                root / "a.csv",
                legacy_cols,
                [["TCS", "EQ", "100", "110", "95", "105", "1000", "05-JUL-2024"]],
            )
            _write_csv(
                root / "b.csv",
                legacy_cols,
                [["TCS", "EQ", "100", "110", "95", "106", "1000", "05-JUL-2024"]],
            )
            with self.assertRaises(RuntimeError):
                consolidate_bhavcopy(root=root, output=out, backup_existing=False, fail_on_conflict=True)


class TestSignalCausalityAndRiskParity(unittest.TestCase):
    def _sample_bars(self) -> list[PriceBar]:
        # Synthetic trending + sharp drawdown series
        closes = [
            100, 101, 102, 103, 104, 105, 106, 107, 108, 109,
            110, 111, 112, 113, 114, 115, 116, 117, 118, 119,
            120, 121, 122, 123, 124, 125, 120, 112, 104, 96,
            90, 92, 95, 99, 104, 109, 114, 118, 122, 126,
        ]
        return [
            PriceBar(f"2024-01-{i+1:02d}", "TEST", float(c), float(c) + 1.0, float(c) - 1.0, float(c), 1000)
            for i, c in enumerate(closes)
        ]

    def test_signals_have_no_lookahead_bias(self):
        bars = self._sample_bars()
        closes = [b.close for b in bars]
        cut = 28
        self.assertEqual(
            sma_crossover_signals(closes, 5, 20)[:cut],
            sma_crossover_signals(closes[:cut], 5, 20),
        )
        self.assertEqual(
            mean_reversion_signals(closes, 20, -1.5)[:cut],
            mean_reversion_signals(closes[:cut], 20, -1.5),
        )

    def test_risk_limits_explain_python_vs_cpp_difference(self):
        bars = self._sample_bars()
        bot = SmaCrossoverBot(short_window=5, long_window=20)
        strict = SimulationRunner(
            initial_cash=100000.0,
            limits=RiskLimits(max_position_fraction=0.95, max_drawdown_pct=20.0, fee_rate=0.001),
        ).run(bot, bars)
        uncapped = SimulationRunner(
            initial_cash=100000.0,
            limits=RiskLimits(max_position_fraction=1.00, max_drawdown_pct=1e9, fee_rate=0.001),
        ).run(bot, bars)
        # Uncapped mode deploys full cash and continues trading after a >20% drawdown.
        self.assertGreaterEqual(len(uncapped.fills), len(strict.fills))
        self.assertNotAlmostEqual(uncapped.final_equity, strict.final_equity, places=2)


if __name__ == "__main__":
    unittest.main()
