"""Horizon Contract 1 backtester CLI.

Reads --prices (date,ticker,open,high,low,close,volume) and --weights
(date,ticker,weight), simulates portfolio rebalancing at the next trading
day's open using fractional shares and proportional transaction costs on both
sides, drifts between rebalances, marks equity at close, and writes
date,equity to --out.

Matches the Genesis 2.0 Singularity evaluator Backtester rules (BT-01..BT-17):
- Fractional shares (no integer truncation)
- Rebalance only when target weights are provided (drift between rebalances)
- Weights on date d execute at the next trading day's open (no look-ahead)
- Weights on the final trading day have no next open and are ignored
- Tickers omitted from a rebalance target are sold (target weight 0)
- Tickers without a bar/open on the rebalance day are skipped and marked at last close
- Cost is read from --cost and charged on |trade notional| on both buys and sells
- Sorts both prices and weights by date; tolerates UTF-8 BOM and CRLF line endings
"""

from __future__ import annotations

import argparse
import csv
import math
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Tuple


def _parse_positive_float(raw: Optional[str]) -> Optional[float]:
    if raw is None:
        return None
    s = raw.strip()
    if not s:
        return None
    try:
        val = float(s)
    except ValueError:
        return None
    if not math.isfinite(val) or val <= 0.0:
        return None
    return val


def _parse_cost_rate(raw_cost: float) -> float:
    if raw_cost < 0.0:
        raise ValueError("cost rate cannot be negative")
    return raw_cost


def run_backtest(
    prices_path: Path,
    weights_path: Path,
    initial_cash: float,
    cost_rate: float,
    out_path: Path,
) -> int:
    if initial_cash <= 0.0:
        raise ValueError("initial cash must be positive")
    cost_rate = _parse_cost_rate(cost_rate)

    # date -> ticker -> (open, close); None if missing/non-positive
    prices_by_date: Dict[str, Dict[str, Tuple[Optional[float], Optional[float]]]] = defaultdict(dict)
    with prices_path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            date = (row.get("date") or "").strip()
            ticker = (row.get("ticker") or "").strip()
            if not date or not ticker:
                continue
            open_px = _parse_positive_float(row.get("open"))
            close_px = _parse_positive_float(row.get("close"))
            prices_by_date[date][ticker] = (open_px, close_px)

    # date -> ticker -> weight (preserve rebalance dates even if all weights are 0)
    weights_by_date: Dict[str, Dict[str, float]] = {}
    with weights_path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            date = (row.get("date") or "").strip()
            ticker = (row.get("ticker") or "").strip()
            if not date or not ticker:
                continue
            wt = float(row["weight"])
            if date not in weights_by_date:
                weights_by_date[date] = {}
            weights_by_date[date][ticker] = wt

    trading_dates = sorted(prices_by_date.keys())
    weight_dates = sorted(weights_by_date.keys())
    w_idx = 0

    cash = float(initial_cash)
    shares: Dict[str, float] = defaultdict(float)
    last_close: Dict[str, float] = {}
    pending_weights: Optional[Dict[str, float]] = None

    out_path.parent.mkdir(parents=True, exist_ok=True)
    days_written = 0

    with out_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["date", "equity"])

        for date in trading_dates:
            day_prices = prices_by_date[date]

            # Step 0: Collect any weight updates strictly earlier than today (R9: next trading open).
            latest_for_today: Optional[Dict[str, float]] = None
            while w_idx < len(weight_dates) and weight_dates[w_idx] < date:
                latest_for_today = weights_by_date[weight_dates[w_idx]]
                w_idx += 1
            if latest_for_today is not None:
                pending_weights = latest_for_today

            # Step 1: Execute any pending rebalance decided on an earlier date (< date).
            if pending_weights is not None:
                # Per docs/backtester_spec_v1.md (R4 with R7 clarified):
                # a held ticker with no row on the execution date is left out of V.
                open_equity = cash
                for ticker, qty in shares.items():
                    if abs(qty) <= 0.0:
                        continue
                    bar = day_prices.get(ticker)
                    bar_open = bar[0] if bar is not None else None
                    if bar_open is not None:
                        open_equity += qty * bar_open

                # Consider both currently held tickers (omitted -> sell to 0)
                # and tickers in the rebalance target.
                all_tickers = sorted(set(shares.keys()) | set(pending_weights.keys()))
                deltas: List[Tuple[str, float, float]] = []

                for ticker in all_tickers:
                    bar = day_prices.get(ticker)
                    open_px = bar[0] if bar is not None else None
                    if open_px is None:
                        # R7: no valid bar/open today -> skip trade, keep position marked at last close.
                        continue
                    target_w = pending_weights.get(ticker, 0.0)
                    target_qty = (open_equity * target_w) / open_px if target_w != 0.0 else 0.0
                    cur_qty = shares.get(ticker, 0.0)
                    delta = target_qty - cur_qty
                    if abs(delta) > 1e-15:
                        deltas.append((ticker, delta, open_px))

                # Execute sells first, then buys; charge cost on |delta * open| on both sides.
                for ticker, delta, open_px in deltas:
                    if delta < 0.0:
                        notional = (-delta) * open_px
                        fee = notional * cost_rate
                        cash += notional - fee
                        new_qty = shares[ticker] + delta
                        if abs(new_qty) <= 1e-12:
                            shares.pop(ticker, None)
                        else:
                            shares[ticker] = new_qty

                for ticker, delta, open_px in deltas:
                    if delta > 0.0:
                        notional = delta * open_px
                        fee = notional * cost_rate
                        cash -= notional + fee
                        shares[ticker] = shares.get(ticker, 0.0) + delta

                pending_weights = None

            # Step 2: Update last close (when valid) and mark portfolio equity at today's close.
            for ticker, (_, close_px) in day_prices.items():
                if close_px is not None:
                    last_close[ticker] = close_px

            close_equity = cash
            for ticker, qty in shares.items():
                if abs(qty) > 0.0:
                    close_equity += qty * last_close.get(ticker, 0.0)

            writer.writerow([date, f"{close_equity:.6f}"])
            days_written += 1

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
