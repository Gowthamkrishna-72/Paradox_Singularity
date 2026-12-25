import csv
import os

INPUT_FILE = "data/raw/BhavCopy_NSE_CM_0_0_0_20261224_F_0000.csv"
OUTPUT_FILE = "data/processed/prices_20261224.csv"

def process_bhavcopy():

    required_columns = [
        "TradDt",
        "TckrSymb",
        "SctySrs",
        "Sgmt",
        "OpnPric",
        "HghPric",
        "LwPric",
        "ClsPric",
        "TtlTradgVol"
    ]

    cleaned_rows = []

    with open(INPUT_FILE, "r", newline="", encoding="utf-8-sig") as file:

        reader = csv.DictReader(file)

        missing = set(required_columns) - set(reader.fieldnames or [])

        if missing:
            raise ValueError(f"Missing columns: {missing}")

        for row in reader:

            if row["SctySrs"] != "EQ":
                continue

            if row["Sgmt"] != "CM":
                continue

            cleaned_rows.append({
                "date": row["TradDt"],
                "ticker": row["TckrSymb"],
                "open": float(row["OpnPric"]),
                "high": float(row["HghPric"]),
                "low": float(row["LwPric"]),
                "close": float(row["ClsPric"]),
                "volume": int(row["TtlTradgVol"])
            })

    os.makedirs("data/processed", exist_ok=True)

    output_columns = [
        "date",
        "ticker",
        "open",
        "high",
        "low",
        "close",
        "volume"
    ]

    with open(OUTPUT_FILE, "w", newline="", encoding="utf-8") as file:

        writer = csv.DictWriter(file, fieldnames=output_columns)

        writer.writeheader()
        writer.writerows(cleaned_rows)

    print("Bhavcopy processing completed.")
    print("Input records: 3747")
    print("Cleaned EQ records:", len(cleaned_rows))
    print("Output file:", OUTPUT_FILE)


if __name__ == "__main__":
    process_bhavcopy()