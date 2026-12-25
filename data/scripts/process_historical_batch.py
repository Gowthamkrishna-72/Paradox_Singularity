import csv
import os
from datetime import datetime

INPUT_DIR = "data/raw/historical_20240701_20240705"
OUTPUT_FILE = "data/processed/historical_prices_20240701_20240705.csv"


def main():

    all_rows = []
    files_processed = 0

    for filename in sorted(os.listdir(INPUT_DIR)):

        if not filename.lower().endswith(".csv"):
            continue

        input_path = os.path.join(INPUT_DIR, filename)

        with open(input_path, "r", newline="", encoding="utf-8-sig") as file:

            reader = csv.DictReader(file)

            required = {
                "SYMBOL", "SERIES", "OPEN", "HIGH",
                "LOW", "CLOSE", "TOTTRDQTY", "TIMESTAMP"
            }

            columns = set(reader.fieldnames or [])

            if not required.issubset(columns):
                raise ValueError(f"Unexpected format in {filename}")

            file_rows = 0

            for row in reader:

                if row["SERIES"].strip() != "EQ":
                    continue

                date = datetime.strptime(
                    row["TIMESTAMP"].strip(), "%d-%b-%Y"
                ).strftime("%Y-%m-%d")

                all_rows.append({
                    "date": date,
                    "ticker": row["SYMBOL"].strip(),
                    "open": float(row["OPEN"]),
                    "high": float(row["HIGH"]),
                    "low": float(row["LOW"]),
                    "close": float(row["CLOSE"]),
                    "volume": int(row["TOTTRDQTY"])
                })

                file_rows += 1

            files_processed += 1

            print(f"PROCESSED: {filename} | EQ records: {file_rows}")

    os.makedirs("data/processed", exist_ok=True)

    columns = [
        "date", "ticker", "open",
        "high", "low", "close", "volume"
    ]

    with open(OUTPUT_FILE, "w", newline="", encoding="utf-8") as file:

        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()
        writer.writerows(all_rows)

    print("\nHISTORICAL BATCH PROCESSING REPORT")
    print("---------------------------------")
    print("Files processed:", files_processed)
    print("Total EQ records:", len(all_rows))
    print("Unique dates:", len(set(row["date"] for row in all_rows)))
    print("Output:", OUTPUT_FILE)


if __name__ == "__main__":
    main()