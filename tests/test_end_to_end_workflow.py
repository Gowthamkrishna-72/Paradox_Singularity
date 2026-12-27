import unittest

from bots.risk_manager import RiskLimits
from bots.strategy_bots import SimulationRunner, SmaCrossoverBot
from research.market_analysis import load_ticker_bars, rolling_sma
from research.strategy_evaluator import evaluate_equity_curve, run_cpp_backtester


class TestEndToEndWorkflow(unittest.TestCase):
    def test_full_research_bot_backtester_pipeline(self):
        csv_path = "data/processed/prices_20240701_20240708.csv"
        bars = load_ticker_bars(csv_path, "RELIANCE")
        self.assertEqual(len(bars), 6)

        sma = rolling_sma([b.close for b in bars], window=2)
        self.assertIsNotNone(sma[-1])

        runner = SimulationRunner(
            initial_cash=100000.0,
            limits=RiskLimits(max_position_fraction=0.9, max_drawdown_pct=15.0),
        )
        sim_res = runner.run(SmaCrossoverBot(short_window=2, long_window=3), bars)
        self.assertEqual(len(sim_res.equity_curve), 6)

        eval_summary = evaluate_equity_curve(sim_res.equity_curve)
        self.assertGreaterEqual(eval_summary.max_drawdown_pct, 0.0)

        cpp_res = run_cpp_backtester(csv_path, "RELIANCE", strategy="buy_hold", initial_cash=100000.0)
        self.assertEqual(cpp_res["TICKER"], "RELIANCE")
        self.assertGreater(float(cpp_res["FINAL_EQUITY"]), 100000.0)

    def test_multi_ticker_workflow_cli(self):
        from research.run_workflow import execute_workflow

        csv_path = "data/processed/prices_20240701_20240708.csv"
        for ticker in ("RELIANCE", "HDFCBANK", "TCS"):
            out = execute_workflow(csv_path, ticker, strategy="sma", initial_cash=100000.0)
            self.assertEqual(out["ticker"], ticker)
            self.assertEqual(out["bars"], 6)
            self.assertEqual(out["cpp_backtester"]["TICKER"], ticker)


if __name__ == "__main__":
    unittest.main()
