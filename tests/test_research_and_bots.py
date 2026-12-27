import unittest

from bots.risk_manager import RiskLimits, RiskManager
from bots.strategy_bots import MeanReversionBot, SimulationRunner, SmaCrossoverBot
from research.market_analysis import PriceBar, load_ticker_bars, rolling_rsi, rolling_sma, rolling_volatility
from research.signal_generator import mean_reversion_signals, sma_crossover_signals
from research.strategy_evaluator import evaluate_equity_curve, run_cpp_backtester


class TestResearchAndBots(unittest.TestCase):
    def test_market_analysis_indicators(self):
        closes = [100.0 + i for i in range(25)]
        sma5 = rolling_sma(closes, 5)
        self.assertIsNone(sma5[3])
        self.assertAlmostEqual(sma5[4], 102.0)

        rsi = rolling_rsi(closes, 14)
        self.assertIsNone(rsi[13])
        self.assertAlmostEqual(rsi[14], 100.0)

        vol = rolling_volatility(closes, 5)
        self.assertIsNone(vol[4])
        self.assertIsNotNone(vol[5])

    def test_signals_and_evaluator(self):
        closes = [100.0 - i for i in range(15)] + [85.0 + i * 2.0 for i in range(15)]
        sigs = sma_crossover_signals(closes, short_window=3, long_window=6)
        self.assertEqual(len(sigs), len(closes))
        self.assertIn("BUY", sigs)

        mr_sigs = mean_reversion_signals(closes, window=10, entry_z=-1.0)
        self.assertEqual(len(mr_sigs), len(closes))

        summary = evaluate_equity_curve([100.0, 105.0, 102.0, 110.0])
        self.assertAlmostEqual(summary.total_return_pct, 10.0)
        self.assertGreater(summary.max_drawdown_pct, 0.0)

    def test_risk_manager_circuit_breaker(self):
        rm = RiskManager(RiskLimits(max_position_fraction=0.5, max_drawdown_pct=10.0))
        ok = rm.size_buy_order(cash=10000.0, current_shares=0, price=100.0, equity=10000.0, peak_equity=10000.0)
        self.assertTrue(ok.approved)
        self.assertEqual(ok.quantity, 50)

        blocked = rm.size_buy_order(cash=8500.0, current_shares=0, price=100.0, equity=8500.0, peak_equity=10000.0)
        self.assertFalse(blocked.approved)

    def test_bot_simulation_and_cpp_integration(self):
        bars = [
            PriceBar("2024-01-01", "TEST", 100 - i, 101 - i, 99 - i, 100 - i, 1000)
            for i in range(10)
        ] + [
            PriceBar(f"2024-01-{11+i:02d}", "TEST", 90 + i * 2, 92 + i * 2, 89 + i * 2, 90 + i * 2, 1000)
            for i in range(15)
        ]
        runner = SimulationRunner(initial_cash=50000.0)
        res = runner.run(SmaCrossoverBot(short_window=3, long_window=6), bars)
        self.assertEqual(len(res.equity_curve), len(bars))
        self.assertGreaterEqual(len(res.fills), 1)

        mr_res = runner.run(MeanReversionBot(window=6, entry_z=-1.0), bars)
        self.assertEqual(len(mr_res.equity_curve), len(bars))

        loaded = load_ticker_bars("data/processed/prices_20240701_20240708.csv", "RELIANCE")
        self.assertEqual(len(loaded), 6)

        cpp_res = run_cpp_backtester("data/processed/prices_20240701_20240708.csv", "RELIANCE", "buy_hold")
        self.assertEqual(cpp_res["TICKER"], "RELIANCE")
        self.assertEqual(cpp_res["BARS"], "6")


if __name__ == "__main__":
    unittest.main()
