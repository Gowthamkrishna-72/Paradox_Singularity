"""Categorize all 2,179 daily price-movement flags in historical_2021_2026_quality_flags.csv."""

import csv
import re
from collections import Counter
from datetime import datetime
from pathlib import Path

FLAGS_FILE = Path("data/logs/historical_2021_2026_quality_flags.csv")
CALENDAR_FILE = Path("data/config/trading_calendar.csv")
BONUS_FILE = Path("data/corporate_actions/raw/bonus_issues_20211225_20261224.csv")
SPLIT_FILE = Path("data/corporate_actions/raw/stock_splits_20211225_20261224.csv")
REPORT_FILE = Path("data/logs/historical_2021_2026_quality_investigation.txt")


def load_calendar_index() -> dict:
    with CALENDAR_FILE.open("r", newline="", encoding="utf-8-sig") as handle:
        dates = sorted(row["date"].strip() for row in csv.DictReader(handle))
    return {d: idx for idx, d in enumerate(dates)}


def load_raw_ca_events() -> set:
    events = set()
    for path in (BONUS_FILE, SPLIT_FILE):
        if not path.exists():
            continue
        with path.open("r", newline="", encoding="utf-8-sig") as handle:
            for row in csv.DictReader(handle):
                sym = row["SYMBOL"].strip()
                ex_raw = row["EX-DATE"].strip()
                try:
                    ex_iso = datetime.strptime(ex_raw, "%d-%b-%Y").strftime("%Y-%m-%d")
                    events.add((sym, ex_iso))
                except ValueError:
                    continue
    return events


def main():
    cal_idx = load_calendar_index()
    ca_events = load_raw_ca_events()
    counts = Counter()
    examples = {}

    with FLAGS_FILE.open("r", newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))

    for row in rows:
        cur_date = row["date"].strip()
        ticker = row["ticker"].strip()
        pct = float(row["value"].rstrip("%"))
        details = row["details"]
        m = re.search(r"\((\d{4}-\d{2}-\d{2})\)", details)
        prev_date = m.group(1) if m else ""

        session_gap = (
            cal_idx[cur_date] - cal_idx[prev_date]
            if cur_date in cal_idx and prev_date in cal_idx
            else -1
        )

        if (ticker, cur_date) in ca_events:
            cat = "CORPORATE_ACTION_EX_DATE"
        elif session_gap > 1:
            cat = "MULTI_SESSION_TRADING_GAP"
        elif abs(abs(pct) - 20.0) <= 0.05:
            cat = "EXACT_20PCT_CIRCUIT_MOVE"
        elif pct < -20.0:
            cat = "SINGLE_SESSION_DROP_GT_20PCT"
        else:
            cat = "SINGLE_SESSION_GAIN_GT_20PCT"

        counts[cat] += 1
        examples.setdefault(cat, []).append(f"{cur_date} {ticker} {pct:.2f}% (gap={session_gap})")

    lines = [
        "SINGULARITY 2021-2026 QUALITY FLAGS INVESTIGATION",
        "=" * 50,
        f"Total flags analyzed: {len(rows)}",
        f"Raw corporate-action (symbol, ex_date) index size: {len(ca_events)}",
        "",
        "Breakdown by category:",
    ]
    for cat, cnt in counts.most_common():
        lines.append(f"  - {cat}: {cnt}")
    lines.append("")
    lines.append("Sample flags per category (up to 3):")
    for cat, items in sorted(examples.items()):
        lines.append(f"  [{cat}]")
        for sample in items[:3]:
            lines.append(f"    * {sample}")

    REPORT_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
