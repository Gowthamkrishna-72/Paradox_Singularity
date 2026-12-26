import csv
import os
from decimal import Decimal, InvalidOperation
from datetime import datetime
from collections import defaultdict


# ============================================================
# CONFIGURATION
# ============================================================

FILES = [
    "data/processed/legacy_test_20240705.csv",
    "data/processed/udiff_test_20261224.csv",
    "data/processed/historical_prices_20240701_20240705.csv",
    "data/processed/prices_20240701_20240708.csv"
]

REQUIRED_COLUMNS = [
    "date",
    "ticker",
    "open",
    "high",
    "low",
    "close",
    "volume"
]

TRADING_CALENDAR_FILE = "data/config/trading_calendar.csv"

QUALITY_LOG_FILE = "data/logs/data_quality_flags.csv"

PRICE_MOVE_FILES = {
    "data/processed/prices_20240701_20240708.csv"
}

PRICE_MOVE_THRESHOLD = Decimal("20.0")


# ============================================================
# QUALITY FLAG LOGGER
# ============================================================

class QualityLogger:

    def __init__(self):
        self.flags = []
        self.seen = set()

    def add(self, date, ticker, check, action, dataset):

        key = (date, ticker, check, dataset)

        if key in self.seen:
            return

        self.seen.add(key)

        self.flags.append({
            "date": date,
            "ticker": ticker,
            "check": check,
            "action": action,
            "dataset": dataset
        })

    def save(self):

        os.makedirs("data/logs", exist_ok=True)

        fieldnames = [
            "date",
            "ticker",
            "check",
            "action",
            "dataset"
        ]

        # Overwrite the previous run's log.
        with open(
            QUALITY_LOG_FILE,
            "w",
            newline="",
            encoding="utf-8"
        ) as file:

            writer = csv.DictWriter(
                file,
                fieldnames=fieldnames
            )

            writer.writeheader()
            writer.writerows(self.flags)

        print("\nQuality flags recorded:", len(self.flags))
        print("Quality log:", QUALITY_LOG_FILE)


# ============================================================
# TRADING CALENDAR
# ============================================================

def load_trading_calendar():

    if not os.path.exists(TRADING_CALENDAR_FILE):

        print(
            "\nWARNING: Trading calendar not found."
            "\nWeekend checks will run, but exchange holidays "
            "cannot be independently verified."
        )

        return None

    trading_dates = set()

    with open(
        TRADING_CALENDAR_FILE,
        "r",
        newline="",
        encoding="utf-8-sig"
    ) as file:

        reader = csv.DictReader(file)

        if not reader.fieldnames or "date" not in reader.fieldnames:

            raise ValueError(
                "Trading calendar must contain a date column."
            )

        for row in reader:

            date_value = row["date"].strip()

            trading_dates.add(
                datetime.strptime(
                    date_value,
                    "%Y-%m-%d"
                ).date()
            )

    print(
        "\nTrading calendar loaded:",
        len(trading_dates),
        "dates"
    )

    return trading_dates


# ============================================================
# DATE VALIDATION
# ============================================================

def check_trading_dates(records, dataset, calendar, logger):

    invalid_count = 0

    for date_value, ticker in records:

        try:

            date = datetime.strptime(
                date_value,
                "%Y-%m-%d"
            ).date()

        except ValueError:

            logger.add(
                date_value,
                ticker,
                "invalid_date",
                "Flagged: invalid ISO date.",
                dataset
            )

            invalid_count += 1
            continue

        if calendar is not None:

            if date not in calendar:

                logger.add(
                    date_value,
                    ticker,
                    "not_a_trading_day",
                    "Flagged: date absent from exchange calendar.",
                    dataset
                )

                invalid_count += 1

        elif date.weekday() >= 5:

            logger.add(
                date_value,
                ticker,
                "not_a_weekday",
                "Flagged: weekend date requires special-session verification.",
                dataset
            )

            invalid_count += 1

    print("Invalid trading-date flags:", invalid_count)


# ============================================================
# MISSING TRADING DAYS
# ============================================================

def check_missing_trading_days(
    records,
    dataset,
    calendar,
    logger
):

    # Without an exchange calendar, missing sessions cannot
    # be reliably distinguished from non-trading securities.
    if calendar is None:

        print(
            "Missing trading-day check: skipped "
            "(exchange calendar unavailable)."
        )

        return 0

    ticker_dates = defaultdict(set)

    all_dates = set()

    for date_value, ticker in records:

        try:

            date = datetime.strptime(
                date_value,
                "%Y-%m-%d"
            ).date()

        except ValueError:
            continue

        ticker_dates[ticker].add(date)
        all_dates.add(date)

    if not all_dates:
        return 0

    first_date = min(all_dates)
    last_date = max(all_dates)

    expected_dates = {
        date for date in calendar
        if first_date <= date <= last_date
    }

    missing_count = 0

    for ticker, actual_dates in ticker_dates.items():

        missing_dates = expected_dates - actual_dates

        for missing_date in sorted(missing_dates):

            logger.add(
                missing_date.isoformat(),
                ticker,
                "missing_trading_day",
                "Flagged for review; no data automatically filled.",
                dataset
            )

            missing_count += 1

    print("Missing trading-day flags:", missing_count)

    return missing_count


# ============================================================
# DAILY PRICE MOVEMENT CHECK
# ============================================================

def check_daily_price_moves(rows, dataset, logger):

    if dataset not in PRICE_MOVE_FILES:

        print("Daily move check: skipped for raw test dataset.")
        return

    ticker_prices = defaultdict(list)

    for row in rows:

        try:

            date = datetime.strptime(
                row["date"],
                "%Y-%m-%d"
            ).date()

            close = Decimal(row["close"])

            if not close.is_finite() or close <= 0:
                continue

            ticker_prices[row["ticker"]].append(
                (date, close)
            )

        except (
            ValueError,
            InvalidOperation,
            KeyError,
            TypeError
        ):
            continue

    flagged_count = 0

    for ticker, prices in ticker_prices.items():

        prices.sort(key=lambda item: item[0])

        for index in range(1, len(prices)):

            previous_date, previous_close = prices[index - 1]

            current_date, current_close = prices[index]

            if previous_close <= 0:
                continue

            percentage_change = (
                (current_close - previous_close)
                / previous_close
            ) * Decimal("100")

            # Decimal avoids floating-point boundary errors.
            if abs(percentage_change) > PRICE_MOVE_THRESHOLD:

                logger.add(
                    current_date.isoformat(),
                    ticker,
                    "move_beyond_20pct",
                    (
                        f"Flagged: daily close movement "
                        f"{percentage_change:.2f}%. "
                        f"Check corporate actions and source data."
                    ),
                    dataset
                )

                flagged_count += 1

    print("Daily movement flags:", flagged_count)


# ============================================================
# DATASET ROW COUNT CHECK
# ============================================================

def report_row_count(records):

    if not records:

        print("Row count check: no records available.")
        return

    dates = set()
    tickers = set()

    for date, ticker in records:

        dates.add(date)
        tickers.add(ticker)

    actual_rows = len(records)

    approximate_rows = len(dates) * len(tickers)

    print("\nROW COUNT ANALYSIS")
    print("------------------")

    print("Unique trading dates:", len(dates))
    print("Unique stocks:", len(tickers))
    print("Actual rows:", actual_rows)
    print("Approximate rows:", approximate_rows)

    if approximate_rows:

        coverage = (
            actual_rows / approximate_rows
        ) * 100

        print(f"Approximate row coverage: {coverage:.2f}%")


# ============================================================
# SECOND SOURCE CHECK
# ============================================================

def report_second_source_status():

    reference_file = (
        "data/processed/second_source_prices.csv"
    )

    print("\nSECOND SOURCE COMPARISON")
    print("------------------------")

    if os.path.exists(reference_file):

        print(
            "Reference dataset found:",
            reference_file
        )

        print(
            "Independent comparison must use matching "
            "split/bonus adjustment conventions."
        )

    else:

        print(
            "NOT RUN: Independent reference dataset "
            "has not been added."
        )

        print(
            "Manual comparison of 20 random rows remains pending."
        )


# ============================================================
# INDIVIDUAL FILE VALIDATION
# ============================================================

def validate_file(input_file, calendar, logger):

    errors = []

    records = []
    rows = []

    with open(
        input_file,
        "r",
        newline="",
        encoding="utf-8-sig"
    ) as file:

        reader = csv.DictReader(file)

        if reader.fieldnames != REQUIRED_COLUMNS:

            errors.append("Incorrect column structure")

            print("\nVALIDATION REPORT")
            print("-----------------")

            print("File:", input_file)
            print("Errors:", len(errors))
            print("VALIDATION FAILED")

            return False

        for row_number, row in enumerate(reader, start=2):

            try:

                date = row["date"].strip()
                ticker = row["ticker"].strip()

                if not date or not ticker:

                    errors.append(
                        f"Row {row_number}: Missing date or ticker"
                    )

                    continue

                open_price = float(row["open"])
                high_price = float(row["high"])
                low_price = float(row["low"])
                close_price = float(row["close"])
                volume = float(row["volume"])

                prices = [
                    open_price,
                    high_price,
                    low_price,
                    close_price
                ]

                if not all(
                    value == value and abs(value) != float("inf")
                    for value in prices
                ):

                    errors.append(
                        f"Row {row_number}: Non-finite price"
                    )

                    continue

                if min(prices) <= 0:

                    errors.append(
                        f"Row {row_number}: Price must be above zero"
                    )

                if low_price > open_price or low_price > close_price:

                    errors.append(
                        f"Row {row_number}: Low price violation"
                    )

                if high_price < open_price or high_price < close_price:

                    errors.append(
                        f"Row {row_number}: High price violation"
                    )

                if high_price < low_price:

                    errors.append(
                        f"Row {row_number}: High below low"
                    )

                if not (
                    volume == volume
                    and abs(volume) != float("inf")
                    and volume >= 0
                ):

                    errors.append(
                        f"Row {row_number}: Invalid volume"
                    )

                datetime.strptime(
                    date,
                    "%Y-%m-%d"
                )

                records.append((date, ticker))
                rows.append(row)

            except (ValueError, TypeError):

                errors.append(
                    f"Row {row_number}: Invalid date or numeric value"
                )

    # Duplicate date/ticker check

    duplicates = len(records) - len(set(records))

    if duplicates:

        errors.append(
            f"Duplicate date/ticker records: {duplicates}"
        )

    # Data quality checks

    check_trading_dates(
        records,
        input_file,
        calendar,
        logger
    )

    check_missing_trading_days(
        records,
        input_file,
        calendar,
        logger
    )

    check_daily_price_moves(
        rows,
        input_file,
        logger
    )

    report_row_count(records)

    # Validation report

    print("\nVALIDATION REPORT")
    print("-----------------")

    print("File:", input_file)
    print("Total records:", len(records))
    print("Errors:", len(errors))
    print("Duplicate records:", duplicates)

    if errors:

        for error in errors[:20]:
            print(error)

        print("VALIDATION FAILED")

    else:

        print("STRUCTURAL VALIDATION PASSED")

    return len(errors) == 0


# ============================================================
# MAIN
# ============================================================

def main():

    print("\nSINGULARITY DATA QUALITY VALIDATOR")
    print("=================================")

    logger = QualityLogger()

    calendar = load_trading_calendar()

    all_passed = True

    for input_file in FILES:

        print("\n=================================")

        if not os.path.exists(input_file):

            print("File not found:", input_file)

            all_passed = False
            continue

        if not validate_file(
            input_file,
            calendar,
            logger
        ):

            all_passed = False

    logger.save()

    report_second_source_status()

    print("\nFINAL RESULT")
    print("============")

    if all_passed:

        print("ALL STRUCTURAL VALIDATIONS PASSED")

    else:

        print("ONE OR MORE STRUCTURAL VALIDATIONS FAILED")

    print(
        "\nIMPORTANT: Quality flags require investigation. "
        "They are not automatically corrected."
    )


if __name__ == "__main__":
    main()