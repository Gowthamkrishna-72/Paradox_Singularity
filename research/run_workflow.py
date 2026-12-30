"""Unified simulation-only research & backtesting workflow CLI."""

import argparse
import json
import sys
from pathlib import Path

# Allow running directly as `python research/run_workflow.py` without PYTHONPATH.
_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from bots.risk_manager import RiskLimits
from bots.strategy_bots import MeanReversionBot, SimulationRunner, SmaCrossoverBot
from research.market_analysis import load_ticker_bars, rolling_rsi, rolling_sma
from research.strategy_evaluator import evaluate_equity_curve, run_cpp_backtester


def execute_workflow(csv_path: str, ticker: str, strategy: str = "sma", initial_cash: float = 100000.0) -> dict:
    bars = load_ticker_bars(csv_path, ticker)
    if not bars:
        raise ValueError(f"No bars found for ticker {ticker} in {csv_path}")

    closes = [b.close for b in bars]
    sma5 = rolling_sma(closes, 5)
    rsi14 = rolling_rsi(closes, 14)

    bot = (
        MeanReversionBot(window=20, entry_z=-1.5)
        if strategy == "mean_rev"
        else SmaCrossoverBot(short_window=5, long_window=20)
    )
    runner = SimulationRunner(
        initial_cash=initial_cash,
        limits=RiskLimits(max_position_fraction=0.95, max_drawdown_pct=20.0),
    )
    sim = runner.run(bot, bars)
    eval_metrics = evaluate_equity_curve(sim.equity_curve) if len(sim.equity_curve) >= 2 else None

    cpp_summary = {}
    if (
        Path("backtester/engine/backtester_cli").exists()
        or Path("backtester/engine/backtester_cli.exe").exists()
    ):
        cpp_summary = run_cpp_backtester(csv_path, ticker, strategy=strategy, initial_cash=initial_cash)

    return {
        "ticker": ticker,
        "bars": len(bars),
        "first_date": bars[0].date,
        "last_date": bars[-1].date,
        "latest_sma5": sma5[-1],
        "latest_rsi14": rsi14[-1],
        "python_sim_final_equity": round(sim.final_equity, 2),
        "python_sim_fills": len(sim.fills),
        "python_sim_return_pct": round(eval_metrics.total_return_pct, 4) if eval_metrics else 0.0,
        "cpp_backtester": cpp_summary,
    }


def main():
    parser = argparse.ArgumentParser(description="Run end-to-end Paradox Singularity simulation workflow.")
    parser.add_argument("--csv", required=True, help="Path to OHLCV CSV file")
    parser.add_argument("--ticker", required=True, help="NSE ticker symbol")
    parser.add_argument("--strategy", choices=["sma", "mean_rev"], default="sma")
    parser.add_argument("--cash", type=float, default=100000.0)
    args = parser.parse_args()
    print(json.dumps(execute_workflow(args.csv, args.ticker, args.strategy, args.cash), indent=2))


if __name__ == "__main__":
    main()
