import csv
import os
import re
from collections import defaultdict
from datetime import datetime
from decimal import Decimal, InvalidOperation

INPUT_FILE = "data/processed/historical_prices_20240701_20240708.csv"

CORPORATE_ACTIONS_FILE = (
    "data/corporate_actions/processed/corporate_actions.csv"
)

ADJUSTED_OUTPUT = (
    "data/processed/adjusted_historical_prices_20240701_20240708.csv"
)

FINAL_OUTPUT = "data/processed/prices_20240701_20240708.csv"

AUDIT_OUTPUT = (
    "data/logs/corporate_action_adjustment_log_20240701_20240708.csv"
)

REQUIRED_PRICE_COLUMNS = [
    "date", "ticker", "open", "high",
    "low", "close", "volume"
]


def parse_date(value):
    return datetime.strptime(value, "%Y-%m-%d").date()


def calculate_factor(action):
    action_type = action["action_type"].strip().lower()
    ratio = action["ratio"].strip()

    match = re.fullmatch(r"(\d+):(\d+)", ratio)

    if not match:
        raise ValueError(f"Invalid corporate action ratio: {ratio}")

    first_value = Decimal(match.group(1))
    second_value = Decimal(match.group(2))

    if first_value <= 0 or second_value <= 0:
        raise ValueError(f"Invalid corporate action ratio: {ratio}")

    if action_type == "bonus":
        new_shares = first_value
        existing_shares = second_value

        return (
            new_shares + existing_shares
        ) / existing_shares

    if action_type == "split":
        old_value = first_value
        new_value = second_value

        return old_value / new_value

    raise ValueError(
        f"Unsupported corporate action: {action_type}"
    )


def adjust_ohlcv(raw_values, raw_volume, factor):

    if factor <= 0:
        raise ValueError("Adjustment factor must be positive")

    if raw_volume < 0:
        raise ValueError("Volume cannot be negative")

    adjusted_values = {
        column: value / factor
        for column, value in raw_values.items()
    }

    adjusted_volume = raw_volume * factor

    return adjusted_values, adjusted_volume


def load_corporate_actions():

    actions = defaultdict(list)

    with open(
        CORPORATE_ACTIONS_FILE,
        "r",
        newline="",
        encoding="utf-8-sig"
    ) as file:

        reader = csv.DictReader(file)

        required_columns = {
            "symbol",
            "action_type",
            "ex_date",
            "ratio",
            "adjustment_factor"
        }

        if not required_columns.issubset(reader.fieldnames or []):
            raise ValueError(
                "Corporate actions CSV has incorrect columns."
            )

        for row in reader:

            ticker = row["symbol"].strip()
            ex_date = parse_date(row["ex_date"])

            factor = calculate_factor(row)

            recorded_factor = row.get(
                "adjustment_factor", ""
            ).strip()

            if recorded_factor:

                recorded = Decimal(recorded_factor)

                if abs(recorded - factor) > Decimal("0.000001"):
                    raise ValueError(
                        f"Factor mismatch for {ticker} "
                        f"on {ex_date}: "
                        f"recorded={recorded}, calculated={factor}"
                    )

            if factor <= 0:
                raise ValueError(
                    f"Invalid factor for {ticker}"
                )

            actions[ticker].append({
                "ex_date": ex_date,
                "factor": factor,
                "action_type": row["action_type"],
                "ratio": row["ratio"]
            })

    for ticker in actions:
        actions[ticker].sort(
            key=lambda item: item["ex_date"]
        )

    return actions

def get_cumulative_factor(ticker, price_date, corporate_actions):

    factor = Decimal("1")

    for action in corporate_actions.get(ticker, []):

        if price_date < action["ex_date"]:
            factor *= action["factor"]

    return factor

def main():

    os.makedirs("data/processed", exist_ok=True)
    os.makedirs("data/logs", exist_ok=True)

    corporate_actions = load_corporate_actions()

    adjusted_rows = []
    audit_rows = []

    seen_records = set()

    with open(
        INPUT_FILE,
        "r",
        newline="",
        encoding="utf-8-sig"
    ) as file:

        reader = csv.DictReader(file)

        if reader.fieldnames != REQUIRED_PRICE_COLUMNS:
            raise ValueError(
                "Historical price CSV has incorrect columns."
            )

        for row in reader:

            ticker = row["ticker"].strip()
            price_date = parse_date(row["date"])

            if not ticker:
                raise ValueError("Missing ticker.")

            key = (price_date, ticker)

            if key in seen_records:
                raise ValueError(
                    f"Duplicate record: {key}"
                )

            seen_records.add(key)

            factor = get_cumulative_factor(
                ticker,
                price_date,
                corporate_actions
            )

            for action in corporate_actions.get(ticker, []):

                if price_date < action["ex_date"]:

                    audit_rows.append({
                        "date": price_date.isoformat(),
                        "ticker": ticker,
                        "ex_date": action["ex_date"].isoformat(),
                        "action_type": action["action_type"],
                        "ratio": action["ratio"],
                        "factor": str(action["factor"])
                    })

            raw_values = {}

            for column in ["open", "high", "low", "close"]:

                try:
                    value = Decimal(row[column])
                except InvalidOperation:
                    raise ValueError(
                        f"Invalid {column} price for {ticker}"
                    )

                if not value.is_finite() or value <= 0:
                    raise ValueError(
                        f"Invalid {column} price for {ticker}"
                    )

                raw_values[column] = value

            raw_volume = Decimal(row["volume"])

            if not raw_volume.is_finite() or raw_volume < 0:
                raise ValueError(
                    f"Invalid volume for {ticker}"
                )

            if (
                raw_values["low"] > raw_values["open"]
                or raw_values["low"] > raw_values["close"]
                or raw_values["high"] < raw_values["open"]
                or raw_values["high"] < raw_values["close"]
                or raw_values["low"] > raw_values["high"]
            ):
                raise ValueError(
                    f"OHLC relationship violation for {ticker}"
                )

            adjusted_values, adjusted_volume = adjust_ohlcv(
                raw_values,
                raw_volume,
                factor
            )

            output_row = {
                "date": row["date"],
                "ticker": ticker,

                "raw_open": str(raw_values["open"]),
                "raw_high": str(raw_values["high"]),
                "raw_low": str(raw_values["low"]),
                "raw_close": str(raw_values["close"]),
                "raw_volume": str(raw_volume),

                "adjusted_open": str(adjusted_values["open"]),
                "adjusted_high": str(adjusted_values["high"]),
                "adjusted_low": str(adjusted_values["low"]),
                "adjusted_close": str(adjusted_values["close"]),
                "adjusted_volume": str(adjusted_volume),

                "cumulative_factor": str(factor)
            }

            adjusted_rows.append(output_row)

    adjusted_columns = [
        "date", "ticker",
        "raw_open", "raw_high", "raw_low",
        "raw_close", "raw_volume",
        "adjusted_open", "adjusted_high",
        "adjusted_low", "adjusted_close",
        "adjusted_volume", "cumulative_factor"
    ]

    with open(
        ADJUSTED_OUTPUT,
        "w",
        newline="",
        encoding="utf-8"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=adjusted_columns
        )

        writer.writeheader()
        writer.writerows(adjusted_rows)

    with open(
        FINAL_OUTPUT,
        "w",
        newline="",
        encoding="utf-8"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=REQUIRED_PRICE_COLUMNS
        )

        writer.writeheader()

        for row in adjusted_rows:

            writer.writerow({
                "date": row["date"],
                "ticker": row["ticker"],
                "open": row["adjusted_open"],
                "high": row["adjusted_high"],
                "low": row["adjusted_low"],
                "close": row["adjusted_close"],
                "volume": row["adjusted_volume"]
            })

    audit_columns = [
        "date", "ticker", "ex_date",
        "action_type", "ratio", "factor"
    ]

    with open(
        AUDIT_OUTPUT,
        "w",
        newline="",
        encoding="utf-8"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=audit_columns
        )

        writer.writeheader()
        writer.writerows(audit_rows)

    print("\nCORPORATE ACTION ADJUSTMENT REPORT")
    print("---------------------------------")
    print("Input records:", len(adjusted_rows))
    print(
        "Corporate actions loaded:",
        sum(len(v) for v in corporate_actions.values())
    )
    print("Adjustment audit entries:", len(audit_rows))
    print("Adjusted dataset:", ADJUSTED_OUTPUT)
    print("Final dataset:", FINAL_OUTPUT)
    print("Audit log:", AUDIT_OUTPUT)
    print("\nPROCESSING COMPLETED")


if __name__ == "__main__":
    main()