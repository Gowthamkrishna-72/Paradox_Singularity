"""Horizon Contract 1 backtester CLI.

Reads --prices (date,ticker,open,high,low,close,volume) and --weights
(date,ticker,weight), simulates daily target-weight rebalancing at the next
day's open with proportional fee rate --cost, marks equity at close, and
writes date,equity to --out.

Matches the accounting loop in Genesis 2.0 Guide 01 / Backtesting 101:
- Decide weights at close of day t-1
- Execute orders at open of day t (sells before buys)
- Fee = |qty| * open * cost
- Mark equity = cash + sum(shares[s] * close[s])
"""

from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from pathlib import Path
from typing import Dict


def run_backtest(
    prices_path: Path,
    weights_path: Path,
    initial_cash: float,
    cost_rate: float,
    out_path: Path,
) -> int:
    if initial_cash <= 0.0:
        raise ValueError("initial cash must be positive")
    if cost_rate < 0.0:
        raise ValueError("cost rate cannot be negative")

    # date -> ticker -> (open, close)
    prices_by_date: Dict[str, Dict[str, tuple[float, float]]] = defaultdict(dict)
    with prices_path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            date = row["date"].strip()
            ticker = row["ticker"].strip()
            prices_by_date[date][ticker] = (float(row["open"]), float(row["close"]))

    # date -> ticker -> weight
    weights_by_date: Dict[str, Dict[str, float]] = defaultdict(dict)
    with weights_path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            date = row["date"].strip()
            ticker = row["ticker"].strip()
            weights_by_date[date][ticker] = float(row["weight"])

    cash = initial_cash
    shares: Dict[str, int] = defaultdict(int)
    last_close: Dict[str, float] = {}
    prev_weights: Dict[str, float] = {}

    out_path.parent.mkdir(parents=True, exist_ok=True)
    days_written = 0

    with out_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["date", "equity"])

        for date in sorted(prices_by_date.keys()):
            day_prices = prices_by_date[date]

            # Step 1: Execute previous day's target weights at today's open.
            if prev_weights:
                open_equity = cash
                for ticker, qty in shares.items():
                    if qty <= 0:
                        continue
                    px = day_prices[ticker][0] if ticker in day_prices else last_close.get(ticker, 0.0)
                    open_equity += qty * px

                deltas: Dict[str, int] = {}
                tickers = sorted(set(shares.keys()) | set(prev_weights.keys()))
                for ticker in tickers:
                    if ticker not in day_prices:
                        continue
                    open_px = day_prices[ticker][0]
                    if open_px <= 0.0:
                        continue
                    target_w = prev_weights.get(ticker, 0.0)
                    target_qty = int((open_equity * target_w) // open_px) if target_w > 0.0 else 0
                    deltas[ticker] = target_qty - shares.get(ticker, 0)

                # Execute sells first to free cash.
                for ticker, delta in deltas.items():
                    if delta < 0:
                        sell_qty = -delta
                        open_px = day_prices[ticker][0]
                        notional = sell_qty * open_px
                        fee = notional * cost_rate
                        cash += notional - fee
                        shares[ticker] -= sell_qty

                # Execute buys respecting available cash + fee.
                for ticker, delta in deltas.items():
                    if delta > 0:
                        open_px = day_prices[ticker][0]
                        unit_cost = open_px * (1.0 + cost_rate)
                        affordable = int(cash // unit_cost) if unit_cost > 0.0 else 0
                        buy_qty = min(delta, max(0, affordable))
                        if buy_qty > 0:
                            notional = buy_qty * open_px
                            fee = notional * cost_rate
                            cash -= notional + fee
                            shares[ticker] += buy_qty

            # Step 2: Update last close and mark equity at today's close.
            for ticker, (_, close_px) in day_prices.items():
                last_close[ticker] = close_px

            close_equity = cash
            for ticker, qty in shares.items():
                if qty > 0:
                    close_equity += qty * last_close.get(ticker, 0.0)

            writer.writerow([date, f"{close_equity:.6f}"])
            days_written += 1

            # Step 3: Store today's weights for tomorrow's open.
            prev_weights = weights_by_date.get(date, {})

    return days_written


def main() -> None:
    parser = argparse.ArgumentParser(description="Paradox Singularity Horizon Backtester CLI")
    parser.add_argument("--prices", required=True, help="Input prices CSV path")
    parser.add_argument("--weights", required=True, help="Input weights CSV path")
    parser.add_argument("--cash", type=float, required=True, help="Initial cash")
    parser.add_argument("--cost", type=float, required=True, help="Proportional fee rate per side")
    parser.add_argument("--out", required=True, help="Output equity CSV path")
    args = parser.parse_args()
    run_backtest(
        Path(args.prices),
        Path(args.weights),
        args.cash,
        args.cost,
        Path(args.out),
    )


if __name__ == "__main__":
    main()
