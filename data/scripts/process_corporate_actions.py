import csv
import os
import re
from datetime import datetime

BONUS_FILE = "data/corporate_actions/raw/bonus_issues_20211225_20261224.csv"
SPLIT_FILE = "data/corporate_actions/raw/stock_splits_20211225_20261224.csv"

OUTPUT_FILE = "data/corporate_actions/processed/corporate_actions.csv"
REVIEW_FILE = "data/corporate_actions/processed/corporate_actions_review.csv"

UNIVERSE_FILE = "data/config/universe.csv"

OUTPUT_COLUMNS = [
    "symbol",
    "action_type",
    "ex_date",
    "ratio",
    "adjustment_factor",
    "source_purpose",
    "status"
]


def normalize_date(value):
    return datetime.strptime(value.strip(), "%d-%b-%Y").strftime("%Y-%m-%d")


def load_universe():
    with open(UNIVERSE_FILE, "r", newline="", encoding="utf-8-sig") as file:
        return {row["ticker"].strip() for row in csv.DictReader(file)}


def process_bonus_actions(universe):
    valid_actions = []
    review_actions = []

    with open(BONUS_FILE, "r", newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)

        for row in reader:
            symbol = row["SYMBOL"].strip()
            purpose = row["PURPOSE"].strip()

            if symbol not in universe:
                continue

            if "NCRPS" in purpose.upper() or "SCHEME OF ARRANGEMENT" in purpose.upper():
                review_actions.append({
                    "symbol": symbol,
                    "action_type": "bonus",
                    "ex_date": normalize_date(row["EX-DATE"]),
                    "ratio": "",
                    "adjustment_factor": "",
                    "source_purpose": purpose,
                    "status": "REVIEW_REQUIRED"
                })
                continue

            match = re.search(r"Bonus\s*-?\s*(\d+)\s*:\s*(\d+)", purpose, re.IGNORECASE)

            if not match:
                review_actions.append({
                    "symbol": symbol,
                    "action_type": "bonus",
                    "ex_date": normalize_date(row["EX-DATE"]),
                    "ratio": "",
                    "adjustment_factor": "",
                    "source_purpose": purpose,
                    "status": "REVIEW_REQUIRED"
                })
                continue

            bonus_shares = int(match.group(1))
            existing_shares = int(match.group(2))

            if existing_shares <= 0:
                raise ValueError(f"Invalid bonus ratio: {purpose}")

            factor = (bonus_shares + existing_shares) / existing_shares

            valid_actions.append({
                "symbol": symbol,
                "action_type": "bonus",
                "ex_date": normalize_date(row["EX-DATE"]),
                "ratio": f"{bonus_shares}:{existing_shares}",
                "adjustment_factor": f"{factor:.10f}",
                "source_purpose": purpose,
                "status": "VALIDATED_FORMAT"
            })

    return valid_actions, review_actions


def process_split_actions(universe):
    valid_actions = []
    review_actions = []

    with open(SPLIT_FILE, "r", newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)

        for row in reader:
            symbol = row["SYMBOL"].strip()
            purpose = row["PURPOSE"].strip()

            if symbol not in universe:
                continue

            match = re.search(
                r"From\s+Rs\.?\s*(\d+(?:\.\d+)?)\s*/?-?\s*Per Share\s+To\s+(?:Rs\.?|Re)\s*(\d+(?:\.\d+)?)",
                purpose,
                re.IGNORECASE
            )

            if not match:
                review_actions.append({
                    "symbol": symbol,
                    "action_type": "split",
                    "ex_date": normalize_date(row["EX-DATE"]),
                    "ratio": "",
                    "adjustment_factor": "",
                    "source_purpose": purpose,
                    "status": "REVIEW_REQUIRED"
                })
                continue

            old_face_value = float(match.group(1))
            new_face_value = float(match.group(2))
            reported_face_value = float(row["FACE VALUE"])

            if old_face_value <= 0 or new_face_value <= 0:
                raise ValueError(f"Invalid split values: {purpose}")

            if abs(new_face_value - reported_face_value) > 0.000001:
                raise ValueError(
                    f"Face value mismatch for {symbol}: {purpose}"
                )

            factor = old_face_value / new_face_value

            valid_actions.append({
                "symbol": symbol,
                "action_type": "split",
                "ex_date": normalize_date(row["EX-DATE"]),
                "ratio": f"{old_face_value:g}:{new_face_value:g}",
                "adjustment_factor": f"{factor:.10f}",
                "source_purpose": purpose,
                "status": "VALIDATED_FORMAT"
            })

    return valid_actions, review_actions


def write_csv(path, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)

    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=OUTPUT_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def main():
    universe = load_universe()

    bonus_valid, bonus_review = process_bonus_actions(universe)
    split_valid, split_review = process_split_actions(universe)

    valid_actions = bonus_valid + split_valid
    review_actions = bonus_review + split_review

    valid_actions.sort(key=lambda row: (row["symbol"], row["ex_date"]))
    review_actions.sort(key=lambda row: (row["symbol"], row["ex_date"]))

    write_csv(OUTPUT_FILE, valid_actions)
    write_csv(REVIEW_FILE, review_actions)

    print("CORPORATE ACTION PROCESSING REPORT")
    print("---------------------------------")
    print("Universe stocks:", len(universe))
    print("Valid bonus actions:", len(bonus_valid))
    print("Valid split actions:", len(split_valid))
    print("Total valid actions:", len(valid_actions))
    print("Actions requiring review:", len(review_actions))
    print()
    print("Processed output:", OUTPUT_FILE)
    print("Review output:", REVIEW_FILE)


if __name__ == "__main__":
    main()