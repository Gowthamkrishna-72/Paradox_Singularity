"""Horizon Contract 1 strategy CLI.

Reads a prices CSV (date,ticker,open,high,low,close,volume) and writes a causal,
look-ahead-free target weights CSV (date,ticker,weight).

Constraints enforced (per Genesis 2.0 Singularity Submission Guide):
- Weights are never negative (w >= 0.0)
- At most 20% in any single stock (w <= 0.20)
- At most 100% total per day (sum(w) <= 1.0)
- Uses only tickers and dates present in --data
- Strictly causal: weights on date t depend only on closes <= t
"""

from __future__ import annotations

import argparse
import csv
import math
from collections import defaultdict, deque
from pathlib import Path
from typing import Dict, List

MAX_SINGLE_WEIGHT = 0.20
MAX_TOTAL_WEIGHT = 1.00
LOOKBACK_WINDOW = 20


def generate_weights(prices_path: Path, out_path: Path, window: int = LOOKBACK_WINDOW) -> int:
    # Load rows grouped by date -> list of (ticker, close)
    rows_by_date: Dict[str, List[tuple[str, float]]] = defaultdict(list)
    with prices_path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            date = row["date"].strip()
            ticker = row["ticker"].strip()
            close = float(row["close"])
            if date and ticker and close > 0.0:
                rows_by_date[date].append((ticker, close))

    history: Dict[str, deque[float]] = defaultdict(lambda: deque(maxlen=window))
    running_sum: Dict[str, float] = defaultdict(float)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    written = 0

    with out_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["date", "ticker", "weight"])

        for date in sorted(rows_by_date.keys()):
            day_entries = sorted(rows_by_date[date], key=lambda item: item[0])
            active: List[str] = []

            for ticker, close in day_entries:
                buf = history[ticker]
                if len(buf) == window:
                    running_sum[ticker] -= buf[0]
                buf.append(close)
                running_sum[ticker] += close

                if len(buf) == window:
                    sma = running_sum[ticker] / window
                    if close > sma:
                        active.append(ticker)

            if active:
                raw_per_stock = min(MAX_SINGLE_WEIGHT, MAX_TOTAL_WEIGHT / len(active))
                # Floor to 6 decimals so rounded weights never sum above 1.000000.
                per_stock = math.floor(raw_per_stock * 1_000_000) / 1_000_000
            else:
                per_stock = 0.0

            active_set = set(active)
            for ticker, _ in day_entries:
                w = per_stock if ticker in active_set else 0.0
                writer.writerow([date, ticker, f"{w:.6f}"])
                written += 1

    return written


def main() -> None:
    parser = argparse.ArgumentParser(description="Paradox Singularity Horizon Strategy CLI")
    parser.add_argument("--data", required=True, help="Input prices CSV path")
    parser.add_argument("--out", required=True, help="Output weights CSV path")
    args = parser.parse_args()
    generate_weights(Path(args.data), Path(args.out))


if __name__ == "__main__":
    main()
