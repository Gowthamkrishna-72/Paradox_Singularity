import csv
import math
import sqlite3
from datetime import datetime
from pathlib import Path


# ============================================================
# CONFIGURATION
# ============================================================

INPUT_FILE = Path(
    "data/processed/historical_2021_2026/"
    "historical_prices_2021_2026.csv"
)

CALENDAR_FILE = Path("data/config/trading_calendar.csv")

REPORT_FILE = Path(
    "data/logs/full_historical_validation_report.txt"
)

TEMP_DB = Path(
    "data/logs/full_historical_validation_temp.sqlite"
)

EXPECTED_ROWS = 2494000
EXPECTED_FIRST_DATE = "2021-12-27"
EXPECTED_LAST_DATE = "2026-12-24"

REQUIRED_COLUMNS = [
    "date", "ticker", "open", "high",
    "low", "close", "volume"
]


# ============================================================
# HELPERS
# ============================================================

def parse_date(value):
    parsed = datetime.strptime(value, "%Y-%m-%d").date()

    if parsed.isoformat() != value:
        raise ValueError("Non-canonical date")

    return parsed


def validate_calendar():
    with CALENDAR_FILE.open(
        "r", newline="", encoding="utf-8-sig"
    ) as file:

        reader = csv.DictReader(file)

        if reader.fieldnames != ["date"]:
            raise ValueError("Invalid calendar headers")

        calendar = set()

        for row in reader:
            value = row["date"]

            if value is None:
                raise ValueError("Malformed calendar row")

            value = value.strip()
            parsed = parse_date(value)

            if parsed in calendar:
                raise ValueError(f"Duplicate calendar date: {value}")

            calendar.add(parsed)

    if not calendar:
        raise ValueError("Trading calendar is empty")

    return calendar


# ============================================================
# MAIN VALIDATION
# ============================================================

def main():

    print("\nSINGULARITY FULL HISTORICAL VALIDATOR")
    print("=====================================")

    if not INPUT_FILE.exists():
        raise FileNotFoundError(INPUT_FILE)

    if not CALENDAR_FILE.exists():
        raise FileNotFoundError(CALENDAR_FILE)

    if TEMP_DB.exists():
        TEMP_DB.unlink()

    calendar = validate_calendar()

    print("Trading calendar sessions:", len(calendar))

    counts = {
        "records": 0,
        "malformed_rows": 0,
        "invalid_dates": 0,
        "non_trading_dates": 0,
        "empty_tickers": 0,
        "missing_fields": 0,
        "invalid_prices": 0,
        "non_positive_prices": 0,
        "invalid_ohlc": 0,
        "invalid_volume": 0,
        "duplicate_keys": 0
    }

    dataset_dates = set()
    first_date = None
    last_date = None

    connection = sqlite3.connect(TEMP_DB)

    try:
        connection.execute(
            """
            CREATE TABLE seen_keys (
                date TEXT NOT NULL,
                ticker TEXT NOT NULL,
                PRIMARY KEY (date, ticker)
            ) WITHOUT ROWID
            """
        )

        connection.execute("PRAGMA journal_mode = OFF")
        connection.execute("PRAGMA synchronous = OFF")
        connection.execute("PRAGMA temp_store = FILE")

        with INPUT_FILE.open(
            "r", newline="", encoding="utf-8-sig"
        ) as file:

            reader = csv.DictReader(file)

            if reader.fieldnames != REQUIRED_COLUMNS:
                raise ValueError(
                    f"Incorrect CSV headers: {reader.fieldnames}"
                )

            for row in reader:

                counts["records"] += 1

                if None in row:
                    counts["malformed_rows"] += 1
                    continue

                ticker_value = row.get("ticker")

                if ticker_value is None or not ticker_value.strip():
                    counts["empty_tickers"] += 1
                    continue

                ticker = ticker_value.strip()

                missing = any(
                    row.get(column) is None
                    or not row[column].strip()
                    for column in REQUIRED_COLUMNS
                )

                if missing:
                    counts["missing_fields"] += 1
                    continue

                date_value = row["date"].strip()

                try:
                    parsed_date = parse_date(date_value)
                except ValueError:
                    counts["invalid_dates"] += 1
                    continue

                dataset_dates.add(parsed_date)

                if parsed_date not in calendar:
                    counts["non_trading_dates"] += 1

                first_date = (
                    parsed_date if first_date is None
                    else min(first_date, parsed_date)
                )

                last_date = (
                    parsed_date if last_date is None
                    else max(last_date, parsed_date)
                )

                cursor = connection.execute(
                    """
                    INSERT OR IGNORE INTO seen_keys
                    (date, ticker)
                    VALUES (?, ?)
                    """,
                    (date_value, ticker)
                )

                if cursor.rowcount == 0:
                    counts["duplicate_keys"] += 1

                # Validate prices independently.

                try:
                    prices = [
                        float(row["open"]),
                        float(row["high"]),
                        float(row["low"]),
                        float(row["close"])
                    ]

                    if not all(math.isfinite(v) for v in prices):
                        raise ValueError("Non-finite price")

                    open_price, high_price, low_price, close_price = prices

                    if any(v <= 0 for v in prices):
                        counts["non_positive_prices"] += 1

                    if (
                        low_price > open_price
                        or low_price > close_price
                        or high_price < open_price
                        or high_price < close_price
                        or high_price < low_price
                    ):
                        counts["invalid_ohlc"] += 1

                except (ValueError, TypeError, OverflowError):
                    counts["invalid_prices"] += 1

                # Validate volume independently.

                try:
                    volume = float(row["volume"])

                    if not math.isfinite(volume) or volume < 0:
                        counts["invalid_volume"] += 1

                except (ValueError, TypeError, OverflowError):
                    counts["invalid_volume"] += 1

                if counts["records"] % 250000 == 0:
                    print(
                        "Checked records:",
                        counts["records"]
                    )

        connection.commit()

        unique_keys = connection.execute(
            "SELECT COUNT(*) FROM seen_keys"
        ).fetchone()[0]

        missing_dates = sorted(calendar - dataset_dates)
        unexpected_dates = sorted(dataset_dates - calendar)

        results = [
            ("Expected records", EXPECTED_ROWS),
            ("Actual records", counts["records"]),
            ("Unique date/ticker keys", unique_keys),
            ("Duplicate date/ticker keys", counts["duplicate_keys"]),
            ("Malformed rows", counts["malformed_rows"]),
            ("Invalid dates", counts["invalid_dates"]),
            ("Non-trading dates", counts["non_trading_dates"]),
            ("Empty tickers", counts["empty_tickers"]),
            ("Missing fields", counts["missing_fields"]),
            ("Invalid prices", counts["invalid_prices"]),
            ("Non-positive prices", counts["non_positive_prices"]),
            ("Invalid OHLC", counts["invalid_ohlc"]),
            ("Invalid volume", counts["invalid_volume"]),
            ("Calendar sessions", len(calendar)),
            ("Dataset dates", len(dataset_dates)),
            ("Missing calendar dates", len(missing_dates)),
            ("Unexpected dataset dates", len(unexpected_dates)),
            ("First date", first_date),
            ("Last date", last_date)
        ]

        lines = [
            "SINGULARITY FULL HISTORICAL VALIDATION REPORT",
            "=" * 48,
            f"Input: {INPUT_FILE}",
            f"Calendar: {CALENDAR_FILE}",
            ""
        ]

        for label, value in results:
            line = f"{label}: {value}"
            print(line)
            lines.append(line)

        if missing_dates:
            lines.append(
                "Missing dates: "
                + ", ".join(d.isoformat() for d in missing_dates)
            )

        if unexpected_dates:
            lines.append(
                "Unexpected dates: "
                + ", ".join(d.isoformat() for d in unexpected_dates)
            )

        passed = (
            counts["records"] == EXPECTED_ROWS
            and unique_keys == counts["records"]
            and counts["duplicate_keys"] == 0
            and counts["malformed_rows"] == 0
            and counts["invalid_dates"] == 0
            and counts["non_trading_dates"] == 0
            and counts["empty_tickers"] == 0
            and counts["missing_fields"] == 0
            and counts["invalid_prices"] == 0
            and counts["non_positive_prices"] == 0
            and counts["invalid_ohlc"] == 0
            and counts["invalid_volume"] == 0
            and not missing_dates
            and not unexpected_dates
            and first_date is not None
            and first_date.isoformat() == EXPECTED_FIRST_DATE
            and last_date is not None
            and last_date.isoformat() == EXPECTED_LAST_DATE
        )

        status = (
            "FULL HISTORICAL STRUCTURAL VALIDATION: PASS"
            if passed
            else "FULL HISTORICAL STRUCTURAL VALIDATION: FAIL"
        )

        print("\n" + status)
        lines.extend(["", status])

        REPORT_FILE.parent.mkdir(parents=True, exist_ok=True)

        REPORT_FILE.write_text(
            "\n".join(lines) + "\n",
            encoding="utf-8"
        )

        print("Report saved:", REPORT_FILE)

        if not passed:
            raise SystemExit(1)

    finally:
        connection.close()

        if TEMP_DB.exists():
            TEMP_DB.unlink()


if __name__ == "__main__":
    main()
