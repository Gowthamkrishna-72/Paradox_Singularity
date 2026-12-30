import csv
import os
import re
import sys
import tempfile
from collections import Counter
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path


SOURCE_DIR = Path("data/raw/historical_2021_2026/extracted")
OUTPUT_DIR = Path("data/processed/historical_2021_2026")
OUTPUT_FILE = OUTPUT_DIR / "historical_prices_2021_2026.csv"
LOG_FILE = Path("data/logs/historical_processing_log.csv")

OUTPUT_COLUMNS = [
    "date", "ticker", "open", "high",
    "low", "close", "volume"
]

LEGACY_COLUMNS = {
    "SYMBOL", "SERIES", "OPEN", "HIGH",
    "LOW", "CLOSE", "TOTTRDQTY", "TIMESTAMP"
}

UDIFF_COLUMNS = {
    "TradDt", "TckrSymb", "SctySrs", "Sgmt",
    "OpnPric", "HghPric", "LwPric",
    "ClsPric", "TtlTradgVol"
}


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

    raise ValueError("Unrecognized archive date in filename")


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
            raise ValueError(f"Invalid {field}: {value}")

        return result

    except (InvalidOperation, AttributeError):
        raise ValueError(f"Invalid {field}: {value}")


def integer_value(value, field):
    try:
        cleaned = value.strip()

        if not re.fullmatch(r"\d+", cleaned):
            raise ValueError(f"Invalid {field}: {value}")

        return int(cleaned)

    except AttributeError:
        raise ValueError(f"Invalid {field}: {value}")


def process_file(path, writer, seen_keys):
    archive_date = expected_date(path.name)
    count = 0
    skipped = 0
    format_type = None

    with path.open(
        "r", encoding="utf-8-sig", newline=""
    ) as file:

        reader = csv.DictReader(file)
        headers = reader.fieldnames or []

        if len(headers) != len(set(headers)):
            raise ValueError(f"Duplicate CSV headers: {path.name}")

        columns = set(headers)
        format_type = detect_format(columns)

        for line_number, row in enumerate(reader, start=2):

            try:
                if None in row or any(value is None for value in row.values()):
                    raise ValueError("Malformed CSV row: missing or extra fields")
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
                    volume = integer_value(row["TOTTRDQTY"], "volume")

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
                    volume = integer_value(row["TtlTradgVol"], "volume")

                if date != archive_date:
                    raise ValueError(
                        f"CSV date {date} differs from filename date "
                        f"{archive_date}"
                    )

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
                        f"Duplicate date/ticker: {date}/{ticker}"
                    )

                seen_keys.add(key)

                writer.writerow({
                    "date": date,
                    "ticker": ticker,
                    "open": str(open_price),
                    "high": str(high),
                    "low": str(low),
                    "close": str(close),
                    "volume": volume
                })

                count += 1

            except Exception as exc:
                raise ValueError(
                    f"{path.name}, row {line_number}: {exc}"
                ) from exc

    return format_type, count, skipped


def main():
    if not SOURCE_DIR.is_dir():
        raise FileNotFoundError(
            f"Source directory missing: {SOURCE_DIR}"
        )

    files = sorted(SOURCE_DIR.glob("*.csv"))

    if len(files) != 1233:
        raise RuntimeError(
            f"Expected 1233 CSV files, found {len(files)}"
        )

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)

    if OUTPUT_FILE.exists():
        raise FileExistsError(
            f"Output already exists: {OUTPUT_FILE}. "
            "Move or rename it before running."
        )

    if LOG_FILE.exists():
        raise FileExistsError(
            f"Processing log already exists: {LOG_FILE}. "
            "Move or rename it before running."
        )

    seen_keys = set()
    formats = Counter()
    total_rows = 0
    total_skipped = 0
    log_rows = []

    output_temp = None
    log_temp = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="",
            dir=OUTPUT_DIR,
            suffix=".tmp",
            delete=False
        ) as output_file:

            output_temp = Path(output_file.name)
            writer = csv.DictWriter(
                output_file,
                fieldnames=OUTPUT_COLUMNS
            )
            writer.writeheader()

            for index, path in enumerate(files, start=1):

                format_type, count, skipped = process_file(
                    path, writer, seen_keys
                )

                formats[format_type] += 1
                total_rows += count
                total_skipped += skipped

                log_rows.append({
                    "file": path.name,
                    "status": "SUCCESS",
                    "format": format_type,
                    "records": count,
                    "skipped": skipped,
                    "message": ""
                })

                if index % 100 == 0 or index == len(files):
                    print(
                        f"Processed {index}/{len(files)} files | "
                        f"Records: {total_rows}"
                    )

        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="",
            dir=LOG_FILE.parent,
            suffix=".tmp",
            delete=False
        ) as log_file:

            log_temp = Path(log_file.name)

            log_writer = csv.DictWriter(
                log_file,
                fieldnames=[
                    "file", "status", "format",
                    "records", "skipped", "message"
                ]
            )
            log_writer.writeheader()
            log_writer.writerows(log_rows)

        if len(seen_keys) != total_rows:
            raise RuntimeError("Duplicate-key audit failed")

        os.replace(log_temp, LOG_FILE)
        log_temp = None

        try:
            os.replace(output_temp, OUTPUT_FILE)
            output_temp = None
        except Exception:
            if LOG_FILE.exists():
                LOG_FILE.unlink()
            raise

    except Exception:
        for temp_path in (output_temp, log_temp):
            if temp_path and temp_path.exists():
                temp_path.unlink()
        raise

    print("\n========== BULK PROCESSING SUMMARY ==========")
    print("Files processed:", len(files))
    print("Legacy files:", formats["LEGACY"])
    print("UDiFF files:", formats["UDIFF"])
    print("Cleaned records:", total_rows)
    print("Filtered records:", total_skipped)
    print("Unique date/ticker keys:", len(seen_keys))
    print("Output:", OUTPUT_FILE)
    print("Processing log:", LOG_FILE)
    print("\nPROCESSING: PASS")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"\nPROCESSING FAILED: {exc}", file=sys.stderr)
        sys.exit(1)
