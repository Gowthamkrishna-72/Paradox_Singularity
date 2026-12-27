"""Full 2021-2026 daily price-quality and zero-volume anomaly check."""

from collections import defaultdict
import csv
from pathlib import Path

INPUT_FILE = Path("data/processed/historical_2021_2026/historical_prices_2021_2026.csv")
FLAGS_FILE = Path("data/logs/historical_2021_2026_quality_flags.csv")
SUMMARY_FILE = Path("data/logs/historical_2021_2026_quality_summary.txt")

MOVE_THRESHOLD_PCT = 20.0


def run_quality_check(input_path: Path = INPUT_FILE) -> dict:
    if not input_path.exists():
        raise FileNotFoundError(f"Input not found: {input_path}")

    series_by_ticker = defaultdict(list)
    flags = []
    total_rows = 0
    large_moves = 0
    zero_volume = 0

    with input_path.open("r", newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            total_rows += 1
            date = row["date"].strip()
            ticker = row["ticker"].strip()
            close = float(row["close"])
            volume = int(row["volume"])

            if volume == 0:
                zero_volume += 1
                flags.append({
                    "date": date,
                    "ticker": ticker,
                    "check": "zero_volume",
                    "value": "0",
                    "details": "Zero traded volume"
                })

            series_by_ticker[ticker].append((date, close))

    for ticker, points in series_by_ticker.items():
        points.sort(key=lambda item: item[0])
        for idx in range(1, len(points)):
            prev_date, prev_close = points[idx - 1]
            cur_date, cur_close = points[idx]
            if prev_close > 0:
                pct = ((cur_close - prev_close) / prev_close) * 100.0
                if abs(pct) > MOVE_THRESHOLD_PCT:
                    large_moves += 1
                    flags.append({
                        "date": cur_date,
                        "ticker": ticker,
                        "check": "daily_move_gt_20pct",
                        "value": f"{pct:.2f}%",
                        "details": f"Unadjusted close moved from {prev_close} ({prev_date}) to {cur_close}"
                    })

    FLAGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    with FLAGS_FILE.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["date", "ticker", "check", "value", "details"])
        writer.writeheader()
        writer.writerows(flags)

    summary_lines = [
        "SINGULARITY 2021-2026 DAILY DATA QUALITY REPORT",
        "=" * 49,
        f"Input: {input_path}",
        f"Total records scanned: {total_rows}",
        f"Unique tickers observed: {len(series_by_ticker)}",
        f"Daily close move > {MOVE_THRESHOLD_PCT:.1f}% flags: {large_moves}",
        f"Zero-volume flags: {zero_volume}",
        f"Total quality flags logged: {len(flags)}",
        f"Flags file: {FLAGS_FILE}",
    ]
    SUMMARY_FILE.write_text("\n".join(summary_lines) + "\n", encoding="utf-8")
    print("\n".join(summary_lines))

    return {
        "total_rows": total_rows,
        "tickers": len(series_by_ticker),
        "large_moves": large_moves,
        "zero_volume": zero_volume,
        "total_flags": len(flags),
    }


if __name__ == "__main__":
    run_quality_check()
