"""Consolidate Legacy and UDiFF NSE BhavCopy CSV files into a unified OHLCV CSV.

Supports both historical NSE formats:
- Legacy (through 2024-07-05): SYMBOL, SERIES, OPEN, HIGH, LOW, CLOSE, TOTTRDQTY, TIMESTAMP
- UDiFF  (from   2024-07-08): TradDt, TckrSymb, SctySrs, Sgmt, OpnPric, HghPric, LwPric, ClsPric, TtlTradgVol

Features:
- Date and numeric field validation (finite non-negative prices, OHLC sanity, integer volume >= 0)
- Skipped-file reporting with explicit reasons
- Malformed-row reporting without silently aborting valid rows
- Duplicate detection distinguishing identical duplicates from conflicting duplicates
- Year-by-year record counts and ticker summary
- Optional safe backup and atomic replacement when overwriting an existing output file
"""

from __future__ import annotations

import argparse
import csv
import os
import re
import shutil
import tempfile
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Dict, List, Optional, Tuple

DEFAULT_ROOT = Path("data/raw")
DEFAULT_OUTPUT = Path("data/processed/historical_ohlcv.csv")
OUTPUT_COLUMNS = ["date", "ticker", "open", "high", "low", "close", "volume"]

LEGACY_COLUMNS = {
    "SYMBOL",
    "SERIES",
    "OPEN",
    "HIGH",
    "LOW",
    "CLOSE",
    "TOTTRDQTY",
    "TIMESTAMP",
}

UDIFF_COLUMNS = {
    "TradDt",
    "TckrSymb",
    "SctySrs",
    "Sgmt",
    "OpnPric",
    "HghPric",
    "LwPric",
    "ClsPric",
    "TtlTradgVol",
}


@dataclass
class ConsolidationReport:
    files_total: int = 0
    files_processed_legacy: int = 0
    files_processed_udiff: int = 0
    files_skipped: List[Tuple[str, str]] = field(default_factory=list)
    malformed_rows: List[Tuple[str, int, str]] = field(default_factory=list)
    non_eq_rows_skipped: int = 0
    identical_duplicates: int = 0
    conflicting_duplicates: List[Tuple[Tuple[str, str], dict, dict]] = field(default_factory=list)
    unique_records: int = 0
    unique_dates: int = 0
    unique_tickers: int = 0
    first_date: Optional[str] = None
    last_date: Optional[str] = None
    records_by_year: Dict[str, int] = field(default_factory=dict)
    top_tickers: List[Tuple[str, int]] = field(default_factory=list)


def detect_format(fieldnames: List[str]) -> Optional[str]:
    col_set = {c.strip() for c in fieldnames if c is not None}
    if LEGACY_COLUMNS.issubset(col_set):
        return "LEGACY"
    if UDIFF_COLUMNS.issubset(col_set):
        return "UDIFF"
    return None


def _parse_decimal(value: str, field_name: str) -> Decimal:
    try:
        dec = Decimal(value.strip())
    except (InvalidOperation, AttributeError) as exc:
        raise ValueError(f"Invalid {field_name}: {value!r}") from exc
    if not dec.is_finite() or dec < 0:
        raise ValueError(f"Invalid {field_name}: {value!r}")
    return dec


def _parse_int(value: str, field_name: str) -> int:
    cleaned = (value or "").strip()
    if not re.fullmatch(r"\d+", cleaned):
        raise ValueError(f"Invalid {field_name}: {value!r}")
    return int(cleaned)


def _format_decimal(value: Decimal) -> str:
    # Preserve exact numeric representation without scientific notation.
    normalized = format(value.normalize(), "f")
    return "0" if normalized in ("-0", "-0.0", "") else normalized


def _parse_row(row: Dict[str, str], fmt: str) -> Optional[dict]:
    if None in row or any(v is None for v in row.values()):
        raise ValueError("Missing or extra CSV columns")

    if fmt == "LEGACY":
        if row["SERIES"].strip() != "EQ":
            return None
        ticker = row["SYMBOL"].strip()
        if not ticker:
            raise ValueError("Empty ticker")
        date = datetime.strptime(row["TIMESTAMP"].strip(), "%d-%b-%Y").strftime("%Y-%m-%d")
        open_p = _parse_decimal(row["OPEN"], "OPEN")
        high_p = _parse_decimal(row["HIGH"], "HIGH")
        low_p = _parse_decimal(row["LOW"], "LOW")
        close_p = _parse_decimal(row["CLOSE"], "CLOSE")
        volume = _parse_int(row["TOTTRDQTY"], "TOTTRDQTY")
    else:
        if row["SctySrs"].strip() != "EQ" or row["Sgmt"].strip() != "CM":
            return None
        ticker = row["TckrSymb"].strip()
        if not ticker:
            raise ValueError("Empty ticker")
        date = datetime.strptime(row["TradDt"].strip(), "%Y-%m-%d").strftime("%Y-%m-%d")
        open_p = _parse_decimal(row["OpnPric"], "OpnPric")
        high_p = _parse_decimal(row["HghPric"], "HghPric")
        low_p = _parse_decimal(row["LwPric"], "LwPric")
        close_p = _parse_decimal(row["ClsPric"], "ClsPric")
        volume = _parse_int(row["TtlTradgVol"], "TtlTradgVol")

    if high_p < max(open_p, low_p, close_p):
        raise ValueError(f"OHLC violation: high {high_p} < max(O={open_p}, L={low_p}, C={close_p})")
    if low_p > min(open_p, high_p, close_p):
        raise ValueError(f"OHLC violation: low {low_p} > min(O={open_p}, H={high_p}, C={close_p})")

    return {
        "date": date,
        "ticker": ticker,
        "open": _format_decimal(open_p),
        "high": _format_decimal(high_p),
        "low": _format_decimal(low_p),
        "close": _format_decimal(close_p),
        "volume": str(volume),
    }


def _records_equal(a: dict, b: dict) -> bool:
    return (
        a["date"] == b["date"]
        and a["ticker"] == b["ticker"]
        and Decimal(a["open"]) == Decimal(b["open"])
        and Decimal(a["high"]) == Decimal(b["high"])
        and Decimal(a["low"]) == Decimal(b["low"])
        and Decimal(a["close"]) == Decimal(b["close"])
        and int(a["volume"]) == int(b["volume"])
    )


def consolidate_bhavcopy(
    root: Path = DEFAULT_ROOT,
    output: Path = DEFAULT_OUTPUT,
    backup_existing: bool = True,
    fail_on_conflict: bool = True,
    verbose: bool = False,
) -> ConsolidationReport:
    if not root.is_dir():
        raise FileNotFoundError(f"Input root directory not found: {root}")

    csv_files = sorted(root.rglob("*.csv"))
    report = ConsolidationReport(files_total=len(csv_files))
    records: Dict[Tuple[str, str], dict] = {}

    for path in csv_files:
        try:
            with path.open("r", newline="", encoding="utf-8-sig") as handle:
                reader = csv.DictReader(handle)
                if not reader.fieldnames:
                    report.files_skipped.append((str(path), "Empty file / missing header"))
                    continue

                # Strip whitespace around column headers for consistent lookup.
                clean_fieldnames = [c.strip() for c in reader.fieldnames]
                reader.fieldnames = clean_fieldnames

                fmt = detect_format(clean_fieldnames)
                if fmt is None:
                    report.files_skipped.append((str(path), "Unrecognized header schema"))
                    continue

                file_count = 0
                for line_no, row in enumerate(reader, start=2):
                    try:
                        rec = _parse_row(row, fmt)
                    except (ValueError, KeyError) as exc:
                        report.malformed_rows.append((str(path), line_no, str(exc)))
                        continue

                    if rec is None:
                        report.non_eq_rows_skipped += 1
                        continue

                    key = (rec["date"], rec["ticker"])
                    if key in records:
                        if _records_equal(records[key], rec):
                            report.identical_duplicates += 1
                        else:
                            report.conflicting_duplicates.append((key, records[key], rec))
                        continue

                    records[key] = rec
                    file_count += 1

                if fmt == "LEGACY":
                    report.files_processed_legacy += 1
                else:
                    report.files_processed_udiff += 1

                if verbose:
                    print(f"Processed [{fmt}]: {path.name} | new EQ rows: {file_count}")

        except OSError as exc:
            report.files_skipped.append((str(path), f"OS error: {exc}"))

    if fail_on_conflict and report.conflicting_duplicates:
        sample = report.conflicting_duplicates[0]
        raise RuntimeError(
            f"Found {len(report.conflicting_duplicates)} conflicting duplicate(s). "
            f"First conflict key={sample[0]}: {sample[1]} vs {sample[2]}"
        )

    sorted_records = sorted(records.values(), key=lambda x: (x["date"], x["ticker"]))

    output.parent.mkdir(parents=True, exist_ok=True)
    if backup_existing and output.exists():
        backup_path = output.with_suffix(output.suffix + ".bak")
        if not backup_path.exists():
            shutil.copy2(output, backup_path)

    # Atomic write via temporary file in the destination directory.
    fd, tmp_name = tempfile.mkstemp(prefix=".historical_ohlcv_", suffix=".tmp", dir=str(output.parent))
    try:
        with os.fdopen(fd, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=OUTPUT_COLUMNS)
            writer.writeheader()
            writer.writerows(sorted_records)
        os.replace(tmp_name, output)
    except Exception:
        if os.path.exists(tmp_name):
            os.remove(tmp_name)
        raise

    dates = sorted({r["date"] for r in sorted_records})
    ticker_counts = Counter(r["ticker"] for r in sorted_records)
    year_counts = Counter(r["date"][:4] for r in sorted_records)

    report.unique_records = len(sorted_records)
    report.unique_dates = len(dates)
    report.unique_tickers = len(ticker_counts)
    report.first_date = dates[0] if dates else None
    report.last_date = dates[-1] if dates else None
    report.records_by_year = dict(sorted(year_counts.items()))
    report.top_tickers = ticker_counts.most_common(15)
    return report


def print_report(report: ConsolidationReport, output: Path) -> None:
    print("\n===== HISTORICAL DATA REPORT =====")
    print(f"CSV files discovered: {report.files_total}")
    print(f"Files processed (LEGACY): {report.files_processed_legacy}")
    print(f"Files processed (UDIFF): {report.files_processed_udiff}")
    print(f"Files skipped: {len(report.files_skipped)}")
    for path, reason in report.files_skipped[:20]:
        print(f"  SKIP {path}: {reason}")
    print(f"Non-EQ / non-CM rows skipped: {report.non_eq_rows_skipped}")
    print(f"Malformed rows skipped: {len(report.malformed_rows)}")
    for path, line_no, reason in report.malformed_rows[:20]:
        print(f"  MALFORMED {path}:{line_no}: {reason}")
    print(f"Identical duplicate rows deduplicated: {report.identical_duplicates}")
    print(f"Conflicting duplicate rows: {len(report.conflicting_duplicates)}")
    print(f"Unique EQ records: {report.unique_records}")
    print(f"Unique trading dates: {report.unique_dates}")
    print(f"Unique EQ tickers: {report.unique_tickers}")
    print(f"First date: {report.first_date}")
    print(f"Last date: {report.last_date}")
    print(f"Records by year: {report.records_by_year}")
    print(f"Output: {output}")
    print("\nTOP 15 TICKERS")
    for ticker, count in report.top_tickers:
        print(f"{ticker}: {count} records")


def main() -> None:
    parser = argparse.ArgumentParser(description="Consolidate Legacy and UDiFF NSE BhavCopy CSVs.")
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--no-backup", action="store_true")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    report = consolidate_bhavcopy(
        root=args.root,
        output=args.output,
        backup_existing=not args.no_backup,
        fail_on_conflict=True,
        verbose=args.verbose,
    )
    print_report(report, args.output)


if __name__ == "__main__":
    main()
