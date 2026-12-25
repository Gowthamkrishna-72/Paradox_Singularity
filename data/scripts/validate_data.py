import csv
import os

FILES = [
    "data/processed/legacy_test_20240705.csv",
    "data/processed/udiff_test_20261224.csv",
    "data/processed/historical_prices_20240701_20240705.csv"
]

REQUIRED_COLUMNS = [
    "date", "ticker", "open", "high",
    "low", "close", "volume"
]


def validate_file(input_file):

    errors = []
    records = []

    with open(input_file, "r", newline="", encoding="utf-8-sig") as file:

        reader = csv.DictReader(file)

        if reader.fieldnames != REQUIRED_COLUMNS:
            errors.append("Incorrect column structure")

        for row_number, row in enumerate(reader, start=2):

            try:
                if not row["date"] or not row["ticker"]:
                    errors.append(f"Row {row_number}: Missing date or ticker")
                    continue

                open_price = float(row["open"])
                high_price = float(row["high"])
                low_price = float(row["low"])
                close_price = float(row["close"])
                volume = int(row["volume"])

                if min(open_price, high_price, low_price, close_price) <= 0:
                    errors.append(f"Row {row_number}: Invalid price")

                if low_price > open_price or low_price > close_price:
                    errors.append(f"Row {row_number}: Low price violation")

                if high_price < open_price or high_price < close_price:
                    errors.append(f"Row {row_number}: High price violation")

                if volume < 0:
                    errors.append(f"Row {row_number}: Negative volume")

                records.append((row["date"], row["ticker"]))

            except (ValueError, TypeError):
                errors.append(f"Row {row_number}: Invalid numeric value")

    duplicates = len(records) - len(set(records))

    if duplicates:
        errors.append(f"Duplicate date/ticker records: {duplicates}")

    print("\nVALIDATION REPORT")
    print("-----------------")
    print("File:", input_file)
    print("Total records:", len(records))
    print("Errors:", len(errors))

    if errors:
        for error in errors[:20]:
            print(error)

        print("VALIDATION FAILED")
    else:
        print("VALIDATION PASSED")

    return len(errors) == 0


def main():

    all_passed = True

    for input_file in FILES:

        if not os.path.exists(input_file):
            print("File not found:", input_file)
            all_passed = False
            continue

        if not validate_file(input_file):
            all_passed = False

    print("\nFINAL RESULT")

    if all_passed:
        print("BOTH FORMATS VALIDATED SUCCESSFULLY")
    else:
        print("VALIDATION FAILED FOR ONE OR MORE FILES")


if __name__ == "__main__":
    main()