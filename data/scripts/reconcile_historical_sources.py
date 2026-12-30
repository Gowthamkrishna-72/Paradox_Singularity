import argparse
from pathlib import Path
import csv
import re
import sqlite3
import sys
from collections import Counter
from datetime import datetime
from decimal import Decimal, InvalidOperation


# ============================================================
# CONFIGURATION
# ============================================================

SOURCE_DIR = Path("data/raw/historical_2021_2026/extracted")

OUTPUT_FILE = Path(
    "data/processed/historical_2021_2026/"
    "historical_prices_2021_2026.csv"
)

LOG_FILE = Path("data/logs/historical_processing_log.csv")

DB_FILE = Path("data/logs/historical_reconciliation.sqlite")

REPORT_FILE = Path(
    "data/logs/historical_reconciliation_report.txt"
)

MISMATCH_FILE = Path(
    "data/logs/historical_reconciliation_mismatches.csv"
)

EXPECTED_FILES = 1233
EXPECTED_RECORDS = 2494000

OUTPUT_COLUMNS = [
    "date", "ticker", "open",
    "high", "low", "close", "volume"
]

LEGACY_COLUMNS = {
    "SYMBOL", "SERIES", "OPEN", "HIGH",
    "LOW", "CLOSE", "TOTTRDQTY", "TIMESTAMP"
}

UDIFF_COLUMNS = {
    "TradDt", "TckrSymb", "SctySrs",
    "Sgmt", "OpnPric", "HghPric",
    "LwPric", "ClsPric", "TtlTradgVol"
}


# ============================================================
# DATABASE SCHEMA
# ============================================================

CREATE_OUTPUT_TABLE = """
CREATE TABLE output_records (
    date TEXT NOT NULL,
    ticker TEXT NOT NULL,
    open TEXT NOT NULL,
    high TEXT NOT NULL,
    low TEXT NOT NULL,
    close TEXT NOT NULL,
    volume INTEGER NOT NULL,
    source_seen INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (date, ticker)
) WITHOUT ROWID;
"""

CREATE_SOURCE_KEYS_TABLE = """
CREATE TABLE source_keys (
    date TEXT NOT NULL,
    ticker TEXT NOT NULL,
    PRIMARY KEY (date, ticker)
) WITHOUT ROWID;
"""


# ============================================================
# DATABASE INITIALIZATION
# ============================================================

def initialize_database():

    if DB_FILE.exists():
        raise FileExistsError(
            f"Reconciliation database already exists: {DB_FILE}. "
            "Refusing to overwrite."
        )

    connection = sqlite3.connect(DB_FILE)

    try:
        connection.execute("PRAGMA journal_mode=DELETE")
        connection.execute("PRAGMA synchronous=FULL")

        connection.execute(CREATE_OUTPUT_TABLE)
        connection.execute(CREATE_SOURCE_KEYS_TABLE)

        connection.commit()

        tables = sorted(
            row[0]
            for row in connection.execute(
                """
                SELECT name
                FROM sqlite_master
                WHERE type = 'table'
                """
            ).fetchall()
        )

        assert tables == ["output_records", "source_keys"]

        columns = connection.execute(
            "PRAGMA table_info(output_records)"
        ).fetchall()

        column_names = [column[1] for column in columns]

        assert column_names == [
            "date", "ticker", "open", "high",
            "low", "close", "volume", "source_seen"
        ]

        print("\n--- DATABASE INITIALIZATION ---")
        print("Database:", DB_FILE)
        print("Tables:", ", ".join(tables))
        print("Columns:", len(column_names))
        print("Primary key: date + ticker")
        print("SQLite schema verification: PASS")

    except Exception:
        connection.close()

        if DB_FILE.exists():
            DB_FILE.unlink()

        raise

    connection.close()


# ============================================================
# MAIN
# ============================================================
def parse_args():

    parser = argparse.ArgumentParser(
        description="Reconcile consolidated historical CSV against raw Bhavcopy sources."
    )
    parser.add_argument(
        "--init",
        action="store_true",
        help="Initialize a new reconciliation SQLite database and exit."
    )
    parser.add_argument(
        "--import-only",
        action="store_true",
        help="Only import consolidated CSV into an empty database."
    )
    parser.add_argument(
        "--reconcile-only",
        action="store_true",
        help="Run full source-to-output reconciliation against existing DB."
    )
    return parser.parse_args()


def main():

    args = parse_args()

    print("Historical source reconciliation")

    if args.init:
        initialize_database()
        return

    if not DB_FILE.exists():
        initialize_database()

    if args.import_only:
        import_consolidated_output()
        return

    if not args.reconcile_only:
        connection = sqlite3.connect(DB_FILE)
        try:
            existing_count = connection.execute(
                "SELECT COUNT(*) FROM output_records"
            ).fetchone()[0]
        finally:
            connection.close()

        if existing_count == 0:
            import_consolidated_output()

    reconcile_all_sources()



# ============================================================
# CONSOLIDATED OUTPUT IMPORTER
# ============================================================

def import_consolidated_output():

    if not DB_FILE.exists():
        raise FileNotFoundError(
            f"Existing database not found: {DB_FILE}"
        )

    if not OUTPUT_FILE.exists():
        raise FileNotFoundError(
            f"Consolidated output not found: {OUTPUT_FILE}"
        )

    connection = sqlite3.connect(DB_FILE)

    try:
        columns = connection.execute(
            "PRAGMA table_info(output_records)"
        ).fetchall()

        expected_columns = [
            "date", "ticker", "open", "high",
            "low", "close", "volume", "source_seen"
        ]

        if [column[1] for column in columns] != expected_columns:
            raise RuntimeError("Database schema mismatch.")

        existing_count = connection.execute(
            "SELECT COUNT(*) FROM output_records"
        ).fetchone()[0]

        if existing_count != 0:
            raise RuntimeError(
                f"Database is not empty: {existing_count} records. "
                "Import refused."
            )

        print("\n--- CONSOLIDATED CSV IMPORT ---")

        connection.execute("BEGIN")

        imported = 0
        batch = []
        batch_size = 10000

        with OUTPUT_FILE.open(
            "r",
            newline="",
            encoding="utf-8-sig"
        ) as file:

            reader = csv.DictReader(file)

            if reader.fieldnames != OUTPUT_COLUMNS:
                raise ValueError(
                    f"Unexpected CSV headers: {reader.fieldnames}"
                )

            for line_number, row in enumerate(reader, start=2):

                if None in row or any(
                    row.get(column) is None or
                    not row[column].strip()
                    for column in OUTPUT_COLUMNS
                ):
                    raise ValueError(
                        f"Missing or extra fields at line {line_number}"
                    )

                date_value = row["date"].strip()
                ticker = row["ticker"].strip()

                try:
                    datetime.strptime(date_value, "%Y-%m-%d")

                    prices = [
                        Decimal(row[field].strip())
                        for field in ("open", "high", "low", "close")
                    ]

                    if not all(
                        value.is_finite() and value > 0
                        for value in prices
                    ):
                        raise ValueError("Invalid OHLC price")

                    open_price, high_price, low_price, close_price = prices

                    if (
                        high_price < max(open_price, low_price, close_price)
                        or low_price > min(open_price, high_price, close_price)
                    ):
                        raise ValueError("Inconsistent OHLC values")

                    volume = int(row["volume"].strip())

                    if volume < 0:
                        raise ValueError("Negative volume")

                except (ValueError, InvalidOperation) as exc:
                    raise ValueError(
                        f"Invalid record at line {line_number}: {exc}"
                    ) from exc

                batch.append((
                    date_value,
                    ticker,
                    str(prices[0]),
                    str(prices[1]),
                    str(prices[2]),
                    str(prices[3]),
                    volume
                ))

                if len(batch) >= batch_size:

                    connection.executemany(
                        """
                        INSERT INTO output_records
                        (date, ticker, open, high, low, close, volume)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        batch
                    )

                    imported += len(batch)
                    batch.clear()

                    if imported % 250000 == 0:
                        print(f"Imported: {imported:,}")

            if batch:
                connection.executemany(
                    """
                    INSERT INTO output_records
                    (date, ticker, open, high, low, close, volume)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    batch
                )

                imported += len(batch)

        if imported != EXPECTED_RECORDS:
            raise RuntimeError(
                f"Record count mismatch: {imported:,} "
                f"expected {EXPECTED_RECORDS:,}"
            )

        connection.commit()

        actual_count = connection.execute(
            "SELECT COUNT(*) FROM output_records"
        ).fetchone()[0]

        if actual_count != EXPECTED_RECORDS:
            raise RuntimeError("Post-import count verification failed.")

        print("\n--- IMPORT RESULTS ---")
        print("Imported records:", f"{actual_count:,}")
        print("Expected records:", f"{EXPECTED_RECORDS:,}")
        print("Duplicate output keys: 0")
        print("Transaction: COMMITTED")
        print("IMPORT: PASS")

    except Exception:
        connection.rollback()
        print("\nImport transaction rolled back.")
        raise

    finally:
        connection.close()


# ============================================================
# SOURCE PARSING HELPERS
# ============================================================

def expected_date(filename):

    match = re.search(r"_(\d{8})_F_", filename)

    if match:
        return datetime.strptime(
            match.group(1), "%Y%m%d"
        ).strftime("%Y-%m-%d")

    match = re.search(
        r"cm(\d{2}[A-Z]{3}\d{4})bhav",
        filename,
        re.I
    )

    if match:
        return datetime.strptime(
            match.group(1).upper(), "%d%b%Y"
        ).strftime("%Y-%m-%d")

    raise ValueError(
        f"Unrecognized archive date: {filename}"
    )


def detect_format(columns):

    if LEGACY_COLUMNS.issubset(columns):
        return "LEGACY"

    if UDIFF_COLUMNS.issubset(columns):
        return "UDIFF"

    raise ValueError("Unsupported Bhavcopy schema")


def decimal_value(value, field):

    try:
        result = Decimal(value.strip())

        if not result.is_finite() or result < 0:
            raise ValueError(
                f"Invalid {field}: {value}"
            )

        return result

    except (InvalidOperation, AttributeError):
        raise ValueError(
            f"Invalid {field}: {value}"
        )


def integer_value(value, field):

    try:
        cleaned = value.strip()

        if not re.fullmatch(r"\d+", cleaned):
            raise ValueError(
                f"Invalid {field}: {value}"
            )

        return int(cleaned)

    except AttributeError:
        raise ValueError(
            f"Invalid {field}: {value}"
        )


# ============================================================
# SOURCE FILE PARSER & RECONCILIATION
# ============================================================

def iter_source_records(path):
    """Yield validated (format_type, line_number, date, ticker, prices, volume) or skipped counts."""
    archive_date = expected_date(path.name)
    seen_keys = set()
    skipped = 0

    with path.open(
        "r", encoding="utf-8-sig", newline=""
    ) as file:

        reader = csv.DictReader(file)
        headers = reader.fieldnames or []

        if len(headers) != len(set(headers)):
            raise ValueError("Duplicate CSV headers")

        format_type = detect_format(set(headers))

        for line_number, row in enumerate(reader, start=2):

            try:
                if (
                    None in row
                    or any(value is None for value in row.values())
                ):
                    raise ValueError(
                        "Malformed CSV row: missing or extra fields"
                    )

                if format_type == "LEGACY":

                    if (row.get("SERIES") or "").strip() != "EQ":
                        skipped += 1
                        continue

                    date = datetime.strptime(
                        row["TIMESTAMP"].strip(),
                        "%d-%b-%Y"
                    ).strftime("%Y-%m-%d")

                    ticker = row["SYMBOL"].strip()

                    prices = [
                        decimal_value(row[key], key)
                        for key in ("OPEN", "HIGH", "LOW", "CLOSE")
                    ]

                    volume = integer_value(
                        row["TOTTRDQTY"], "volume"
                    )

                else:

                    if (row.get("SctySrs") or "").strip() != "EQ":
                        skipped += 1
                        continue

                    if (row.get("Sgmt") or "").strip() != "CM":
                        skipped += 1
                        continue

                    date = datetime.strptime(
                        row["TradDt"].strip(),
                        "%Y-%m-%d"
                    ).strftime("%Y-%m-%d")

                    ticker = row["TckrSymb"].strip()

                    prices = [
                        decimal_value(row[key], key)
                        for key in (
                            "OpnPric", "HghPric",
                            "LwPric", "ClsPric"
                        )
                    ]

                    volume = integer_value(
                        row["TtlTradgVol"], "volume"
                    )

                if date != archive_date:
                    raise ValueError("Archive date mismatch")

                if not ticker:
                    raise ValueError("Empty ticker")

                if volume < 0:
                    raise ValueError("Negative volume")

                open_price, high, low, close = prices

                if high < max(open_price, low, close):
                    raise ValueError("Invalid high price")

                if low > min(open_price, high, close):
                    raise ValueError("Invalid low price")

                key = (date, ticker)

                if key in seen_keys:
                    raise ValueError(
                        f"Duplicate source key: {date}/{ticker}"
                    )

                seen_keys.add(key)

                yield format_type, line_number, date, ticker, prices, volume

            except Exception as exc:
                raise ValueError(
                    f"{path.name}, row {line_number}: {exc}"
                ) from exc

    return skipped


def reconcile_single_source_file(connection, path):

    counters = Counter()
    archive_date = expected_date(path.name)

    output_rows = connection.execute(
        """
        SELECT ticker, open, high, low, close, volume
        FROM output_records
        WHERE date = ?
        """,
        (archive_date,)
    ).fetchall()

    output_by_ticker = {
        row[0]: (
            Decimal(row[1]),
            Decimal(row[2]),
            Decimal(row[3]),
            Decimal(row[4]),
            int(row[5])
        )
        for row in output_rows
    }

    mismatches = []
    matched_keys = []
    field_names = ("open", "high", "low", "close", "volume")

    gen = iter_source_records(path)
    format_type = None
    try:
        while True:
            fmt, line_number, date, ticker, prices, volume = next(gen)
            format_type = fmt
            counters["source_records"] += 1

            output_values = output_by_ticker.get(ticker)
            if output_values is None:
                counters["missing_output"] += 1
                mismatches.append({
                    "issue_type": "MISSING_IN_OUTPUT",
                    "date": date,
                    "ticker": ticker,
                    "source_file": path.name,
                    "field": "",
                    "source_value": "",
                    "output_value": "",
                    "details": f"Source row {line_number} not found in output_records"
                })
                continue

            matched_keys.append((date, ticker))
            source_values = (*prices, volume)

            for field, source_value, output_value in zip(
                field_names,
                source_values,
                output_values
            ):
                counters["field_comparisons"] += 1

                if source_value != output_value:
                    counters["field_mismatches"] += 1
                    mismatches.append({
                        "issue_type": "FIELD_MISMATCH",
                        "date": date,
                        "ticker": ticker,
                        "source_file": path.name,
                        "field": field,
                        "source_value": str(source_value),
                        "output_value": str(output_value),
                        "details": f"Row {line_number} value mismatch"
                    })

            counters["matched_keys"] += 1

    except StopIteration as stop:
        counters["skipped"] = stop.value or 0

    if matched_keys:
        connection.executemany(
            """
            INSERT INTO source_keys (date, ticker)
            VALUES (?, ?)
            """,
            matched_keys
        )
        connection.executemany(
            """
            UPDATE output_records
            SET source_seen = 1
            WHERE date = ? AND ticker = ?
            """,
            matched_keys
        )

    return format_type, counters, mismatches


def reconcile_all_sources():

    if not DB_FILE.exists():
        raise FileNotFoundError(f"Reconciliation database not found: {DB_FILE}")

    if not SOURCE_DIR.is_dir():
        raise FileNotFoundError(f"Source directory not found: {SOURCE_DIR}")

    files = sorted(SOURCE_DIR.glob("*.csv"))
    if len(files) != EXPECTED_FILES:
        raise RuntimeError(
            f"Expected {EXPECTED_FILES} source CSV files, found {len(files)}"
        )

    connection = sqlite3.connect(DB_FILE)
    totals = Counter()
    formats = Counter()
    all_mismatches = []

    try:
        connection.execute(CREATE_SOURCE_KEYS_TABLE.replace(
            "CREATE TABLE source_keys",
            "CREATE TABLE IF NOT EXISTS source_keys"
        ))

        output_count = connection.execute(
            "SELECT COUNT(*) FROM output_records"
        ).fetchone()[0]

        if output_count != EXPECTED_RECORDS:
            raise RuntimeError(
                f"Expected {EXPECTED_RECORDS:,} output_records, found {output_count:,}"
            )

        print(f"\n--- FULL SOURCE-TO-OUTPUT RECONCILIATION ({len(files)} files) ---")

        connection.execute("BEGIN")
        connection.execute("UPDATE output_records SET source_seen = 0")
        connection.execute("DELETE FROM source_keys")

        for index, path in enumerate(files, start=1):
            format_type, counters, mismatches = reconcile_single_source_file(
                connection, path
            )
            if format_type:
                formats[format_type] += 1
            totals.update(counters)
            all_mismatches.extend(mismatches)

            if index % 100 == 0 or index == len(files):
                print(
                    f"Reconciled {index}/{len(files)} files | "
                    f"Matched: {totals['matched_keys']:,} | "
                    f"Mismatches: {len(all_mismatches)}"
                )

        orphan_rows = connection.execute(
            """
            SELECT date, ticker
            FROM output_records
            WHERE source_seen = 0
            ORDER BY date, ticker
            """
        ).fetchall()

        for date_val, ticker_val in orphan_rows:
            all_mismatches.append({
                "issue_type": "ORPHAN_IN_OUTPUT",
                "date": date_val,
                "ticker": ticker_val,
                "source_file": "",
                "field": "",
                "source_value": "",
                "output_value": "",
                "details": "Present in output_records but not seen in any source file"
            })

        source_key_count = connection.execute(
            "SELECT COUNT(*) FROM source_keys"
        ).fetchone()[0]

        connection.commit()

    except Exception:
        connection.rollback()
        print("\nReconciliation transaction rolled back.")
        raise

    finally:
        connection.close()

    MISMATCH_FILE.parent.mkdir(parents=True, exist_ok=True)
    with MISMATCH_FILE.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=[
                "issue_type", "date", "ticker", "source_file",
                "field", "source_value", "output_value", "details"
            ]
        )
        writer.writeheader()
        writer.writerows(all_mismatches)

    passed = (
        len(files) == EXPECTED_FILES
        and totals["source_records"] == EXPECTED_RECORDS
        and source_key_count == EXPECTED_RECORDS
        and totals["matched_keys"] == EXPECTED_RECORDS
        and totals["missing_output"] == 0
        and totals["field_mismatches"] == 0
        and len(orphan_rows) == 0
    )

    status = "RECONCILIATION: PASS" if passed else "RECONCILIATION: FAIL"

    report_lines = [
        "SINGULARITY HISTORICAL SOURCE RECONCILIATION REPORT",
        "=" * 52,
        f"Source directory: {SOURCE_DIR}",
        f"Consolidated CSV: {OUTPUT_FILE}",
        f"SQLite database: {DB_FILE}",
        "",
        f"Source files processed: {len(files)}",
        f"Legacy files: {formats['LEGACY']}",
        f"UDiFF files: {formats['UDIFF']}",
        f"Source EQ records checked: {totals['source_records']}",
        f"Source non-EQ/non-CM skipped: {totals['skipped']}",
        f"Unique source keys recorded: {source_key_count}",
        f"Output records in database: {output_count}",
        f"Matched keys: {totals['matched_keys']}",
        f"Missing in output: {totals['missing_output']}",
        f"Orphan in output (source_seen=0): {len(orphan_rows)}",
        f"Field comparisons: {totals['field_comparisons']}",
        f"Field mismatches: {totals['field_mismatches']}",
        f"Mismatch log: {MISMATCH_FILE}",
        "",
        status,
    ]

    REPORT_FILE.write_text("\n".join(report_lines) + "\n", encoding="utf-8")

    print("\n" + "\n".join(report_lines))

    if not passed:
        raise RuntimeError("Source-to-output reconciliation failed. See mismatch log.")

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"\nRECONCILIATION FAILED: {exc}", file=sys.stderr)
        sys.exit(1)
