import csv
import os

INPUT_FILE = "data/processed/prices_20261224.csv"
UNIVERSE_FILE = "data/config/universe.csv"
OUTPUT_FILE = "data/processed/universe_prices_20261224.csv"


def filter_universe():

    with open(UNIVERSE_FILE, "r", newline="", encoding="utf-8-sig") as file:
        universe_reader = csv.DictReader(file)
        universe = {row["ticker"].strip() for row in universe_reader}

    filtered_rows = []

    with open(INPUT_FILE, "r", newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)

        for row in reader:
            if row["ticker"] in universe:
                filtered_rows.append(row)

    os.makedirs("data/processed", exist_ok=True)

    columns = [
        "date", "ticker", "open",
        "high", "low", "close", "volume"
    ]

    with open(OUTPUT_FILE, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()
        writer.writerows(filtered_rows)

    matched_tickers = {row["ticker"] for row in filtered_rows}
    missing_tickers = universe - matched_tickers

    print("UNIVERSE FILTER REPORT")
    print("----------------------")
    print("Stocks in universe:", len(universe))
    print("Stocks found:", len(matched_tickers))
    print("Records retained:", len(filtered_rows))
    print("Stocks not found:", len(missing_tickers))

    if missing_tickers:
        print("\nMissing tickers:")
        print(", ".join(sorted(missing_tickers)))

    print("\nOutput:", OUTPUT_FILE)


if __name__ == "__main__":
    filter_universe()