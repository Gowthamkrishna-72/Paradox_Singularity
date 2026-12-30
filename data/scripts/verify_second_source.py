"""Independent second-source historical price verification interface."""

import csv
import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Dict, Tuple

PRIMARY_FILE = Path("data/processed/historical_2021_2026/historical_prices_2021_2026.csv")
SECOND_SOURCE_FILE = Path("data/processed/second_source_prices.csv")
DISCREPANCY_FILE = Path("data/logs/second_source_discrepancies.csv")
REPORT_FILE = Path("data/logs/second_source_verification_report.txt")

REQUIRED_COLUMNS = {"date", "ticker", "open", "high", "low", "close", "volume", "source_name"}


def normalize_date(raw: str) -> str:
    value = raw.strip()
    for fmt in ("%Y-%m-%d", "%d-%b-%Y", "%d/%m/%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(value, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    raise ValueError(f"Unrecognized date format: {raw}")


def compare_sources(
    primary_path: Path = PRIMARY_FILE,
    second_path: Path = SECOND_SOURCE_FILE,
    discrepancy_path: Path = DISCREPANCY_FILE,
    report_path: Path = REPORT_FILE,
    price_tolerance: Decimal = Decimal("0.05"),
) -> Dict[str, int]:
    """Compare second-source OHLCV records against primary consolidated dataset."""
    if not second_path.exists():
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(
            "SECOND-SOURCE PRICE VERIFICATION: BLOCKED\n"
            f"Missing required independent file: {second_path}\n"
            "Required columns: date,ticker,open,high,low,close,volume,source_name\n",
            encoding="utf-8",
        )
        raise FileNotFoundError(f"BLOCKED: Independent file not found: {second_path}")

    second_rows: Dict[Tuple[str, str], dict] = {}
    with second_path.open("r", newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        headers = set(reader.fieldnames or [])
        if not REQUIRED_COLUMNS.issubset(headers):
            raise ValueError(f"Second-source CSV missing required columns: {REQUIRED_COLUMNS - headers}")
        for row in reader:
            key = (normalize_date(row["date"]), row["ticker"].strip().upper())
            second_rows[key] = {
                "open": Decimal(row["open"].strip()),
                "high": Decimal(row["high"].strip()),
                "low": Decimal(row["low"].strip()),
                "close": Decimal(row["close"].strip()),
                "volume": int(row["volume"].strip()),
                "source_name": row["source_name"].strip(),
            }

    matched = 0
    discrepancies = []
    seen_keys = set()

    with primary_path.open("r", newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            key = (row["date"].strip(), row["ticker"].strip().upper())
            if key not in second_rows:
                continue
            seen_keys.add(key)
            matched += 1
            sec = second_rows[key]
            for field in ("open", "high", "low", "close"):
                p_val = Decimal(row[field].strip())
                s_val = sec[field]
                if abs(p_val - s_val) > price_tolerance:
                    discrepancies.append({
                        "date": key[0],
                        "ticker": key[1],
                        "field": field,
                        "primary_value": str(p_val),
                        "second_value": str(s_val),
                        "source_name": sec["source_name"],
                    })
            p_vol = int(row["volume"].strip())
            if p_vol != sec["volume"]:
                discrepancies.append({
                    "date": key[0],
                    "ticker": key[1],
                    "field": "volume",
                    "primary_value": str(p_vol),
                    "second_value": str(sec["volume"]),
                    "source_name": sec["source_name"],
                })

    missing_in_primary = len(set(second_rows.keys()) - seen_keys)

    discrepancy_path.parent.mkdir(parents=True, exist_ok=True)
    with discrepancy_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["date", "ticker", "field", "primary_value", "second_value", "source_name"],
        )
        writer.writeheader()
        writer.writerows(discrepancies)

    passed = matched > 0 and len(discrepancies) == 0 and missing_in_primary == 0
    status = "PASS" if passed else "FAIL"
    report_path.write_text(
        "SECOND-SOURCE PRICE VERIFICATION REPORT\n"
        + "=" * 41 + "\n"
        + f"Primary file: {primary_path}\n"
        + f"Second-source file: {second_path}\n"
        + f"Second-source records: {len(second_rows)}\n"
        + f"Matched keys: {matched}\n"
        + f"Missing in primary: {missing_in_primary}\n"
        + f"Discrepancies: {len(discrepancies)}\n"
        + f"STATUS: {status}\n",
        encoding="utf-8",
    )

    return {
        "second_records": len(second_rows),
        "matched": matched,
        "missing_in_primary": missing_in_primary,
        "discrepancies": len(discrepancies),
    }


if __name__ == "__main__":
    try:
        stats = compare_sources()
        print("Second-source verification complete:", stats)
    except FileNotFoundError as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(2)
