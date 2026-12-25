import csv
import os

UNIVERSE_FILE = "data/config/universe.csv"

PRICE_FILE = (
    "data/processed/"
    "historical_prices_20240701_20240705.csv"
)

OUTPUT_FILE = (
    "data/processed/"
    "historical_universe_exceptions.csv"
)


def main():

    with open(UNIVERSE_FILE, newline="", encoding="utf-8-sig") as file:
        universe = {
            row["ticker"]
            for row in csv.DictReader(file)
        }

    with open(PRICE_FILE, newline="", encoding="utf-8") as file:
        prices = list(csv.DictReader(file))

    historical_tickers = {
        row["ticker"] for row in prices
    }

    exceptions = []

    for ticker in sorted(universe - historical_tickers):

        if ticker == "TMPV":
            reason = (
                "Post-demerger security; historical "
                "TATAMOTORS must not be automatically "
                "mapped to TMPV."
            )
        else:
            reason = "Ticker not found in historical Bhavcopy."

        exceptions.append({
            "ticker": ticker,
            "reason": reason,
            "status": "REQUIRES_REVIEW"
        })

    os.makedirs("data/processed", exist_ok=True)

    with open(OUTPUT_FILE, "w", newline="", encoding="utf-8") as file:

        columns = ["ticker", "reason", "status"]

        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()
        writer.writerows(exceptions)

    print("\nHISTORICAL UNIVERSE EXCEPTION REPORT")
    print("-----------------------------------")
    print("Universe stocks:", len(universe))
    print("Historical tickers:", len(historical_tickers))
    print("Exceptions:", len(exceptions))

    for item in exceptions:
        print(item["ticker"], "-", item["reason"])

    print("\nOutput:", OUTPUT_FILE)


if __name__ == "__main__":
    main()