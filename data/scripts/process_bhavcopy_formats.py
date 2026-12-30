import csv
import os
from datetime import datetime


FILES = [
    {
        "input": "data/raw/historical_20240705/cm05JUL2024bhav.csv",
        "output": "data/processed/legacy_test_20240705.csv"
    },
    {
        "input": "data/raw/BhavCopy_NSE_CM_0_0_0_20261224_F_0000.csv",
        "output": "data/processed/udiff_test_20261224.csv"
    }
]


def convert_date(value, legacy):
    if legacy:
        return datetime.strptime(value, "%d-%b-%Y").strftime("%Y-%m-%d")

    return datetime.strptime(value, "%Y-%m-%d").strftime("%Y-%m-%d")


def process_file(input_file, output_file):

    cleaned_rows = []
    format_type = None

    with open(input_file, "r", newline="", encoding="utf-8-sig") as file:

        reader = csv.DictReader(file)
        columns = set(reader.fieldnames or [])

        if {"SYMBOL", "SERIES", "OPEN", "HIGH", "LOW",
                "CLOSE", "TOTTRDQTY", "TIMESTAMP"}.issubset(columns):

            format_type = "LEGACY"

        elif {"TradDt", "TckrSymb", "SctySrs", "Sgmt",
              "OpnPric", "HghPric", "LwPric",
              "ClsPric", "TtlTradgVol"}.issubset(columns):

            format_type = "UDIFF"

        else:
            raise ValueError(f"Unknown Bhavcopy format: {input_file}")

        for row in reader:

            if format_type == "LEGACY":

                if row["SERIES"].strip() != "EQ":
                    continue

                date = convert_date(row["TIMESTAMP"].strip(), True)
                ticker = row["SYMBOL"].strip()

                open_price = row["OPEN"]
                high_price = row["HIGH"]
                low_price = row["LOW"]
                close_price = row["CLOSE"]
                volume = row["TOTTRDQTY"]

            else:

                if row["SctySrs"].strip() != "EQ":
                    continue

                if row["Sgmt"].strip() != "CM":
                    continue

                date = convert_date(row["TradDt"].strip(), False)
                ticker = row["TckrSymb"].strip()

                open_price = row["OpnPric"]
                high_price = row["HghPric"]
                low_price = row["LwPric"]
                close_price = row["ClsPric"]
                volume = row["TtlTradgVol"]

            if not ticker:
                continue

            cleaned_rows.append({
                "date": date,
                "ticker": ticker,
                "open": float(open_price),
                "high": float(high_price),
                "low": float(low_price),
                "close": float(close_price),
                "volume": int(volume)
            })

    os.makedirs(os.path.dirname(output_file), exist_ok=True)

    output_columns = [
        "date", "ticker", "open", "high",
        "low", "close", "volume"
    ]

    with open(output_file, "w", newline="", encoding="utf-8") as file:

        writer = csv.DictWriter(file, fieldnames=output_columns)
        writer.writeheader()
        writer.writerows(cleaned_rows)

    print("\nBHAVCOPY PROCESSING REPORT")
    print("--------------------------")
    print("Input:", input_file)
    print("Format:", format_type)
    print("Cleaned records:", len(cleaned_rows))
    print("Output:", output_file)


def main():

    for item in FILES:
        process_file(item["input"], item["output"])

    print("\nBoth Bhavcopy formats processed successfully.")


if __name__ == "__main__":
    main()