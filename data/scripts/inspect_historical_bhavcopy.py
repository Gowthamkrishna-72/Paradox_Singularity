import csv

INPUT_FILE = "data/raw/historical_20240705/cm05JUL2024bhav.csv"
UNIVERSE_FILE = "data/config/universe.csv"


def inspect_bhavcopy():

    with open(UNIVERSE_FILE, "r", newline="", encoding="utf-8-sig") as file:
        universe_reader = csv.DictReader(file)
        universe = {row["ticker"].strip() for row in universe_reader}

    found = set()
    total_records = 0
    eq_records = 0

    with open(INPUT_FILE, "r", newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)

        for row in reader:
            total_records += 1

            if row["SERIES"].strip() != "EQ":
                continue

            eq_records += 1
            ticker = row["SYMBOL"].strip()

            if ticker in universe:
                found.add(ticker)

    missing = universe - found

    print("\nHISTORICAL BHAVCOPY INSPECTION")
    print("--------------------------------")
    print("Total records:", total_records)
    print("EQ records:", eq_records)
    print("Universe stocks:", len(universe))
    print("Stocks found:", len(found))
    print("Stocks missing:", len(missing))

    if missing:
        print("\nMissing stocks:")
        print(", ".join(sorted(missing)))


if __name__ == "__main__":
    inspect_bhavcopy()