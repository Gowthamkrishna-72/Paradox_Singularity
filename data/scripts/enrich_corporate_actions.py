"""Enrich corporate_actions.csv with raw NSE metadata, methodology, and affected record counts."""

import csv
from collections import Counter
from datetime import datetime
from pathlib import Path

CA_PROCESSED = Path("data/corporate_actions/processed/corporate_actions.csv")
BONUS_RAW = Path("data/corporate_actions/raw/bonus_issues_20211225_20261224.csv")
SPLITS_RAW = Path("data/corporate_actions/raw/stock_splits_20211225_20261224.csv")
PRICES_FILE = Path("data/processed/historical_2021_2026/historical_prices_2021_2026.csv")
DETAILED_OUT = Path("data/corporate_actions/processed/corporate_actions_detailed.csv")


def load_raw_metadata() -> dict:
    meta = {}
    for kind, path in (("bonus", BONUS_RAW), ("split", SPLITS_RAW)):
        if not path.exists():
            continue
        with path.open("r", newline="", encoding="utf-8-sig") as handle:
            for row in csv.DictReader(handle):
                sym = row["SYMBOL"].strip()
                ex_raw = row["EX-DATE"].strip()
                try:
                    ex_iso = datetime.strptime(ex_raw, "%d-%b-%Y").strftime("%Y-%m-%d")
                except ValueError:
                    continue
                rec_raw = row.get("RECORD DATE", "").strip()
                try:
                    rec_iso = (
                        datetime.strptime(rec_raw, "%d-%b-%Y").strftime("%Y-%m-%d")
                        if rec_raw and rec_raw != "-"
                        else "NOT_PROVIDED"
                    )
                except ValueError:
                    rec_iso = rec_raw or "NOT_PROVIDED"
                meta[(sym, kind, ex_iso)] = {
                    "company_name": row.get("COMPANY NAME", "").strip(),
                    "record_date": rec_iso,
                    "primary_source_ref": str(path).replace("\\", "/"),
                }
    return meta


def main():
    raw_meta = load_raw_metadata()
    with CA_PROCESSED.open("r", newline="", encoding="utf-8-sig") as handle:
        actions = list(csv.DictReader(handle))

    target_symbols = {row["symbol"].strip() for row in actions}
    affected_counts = Counter()

    if PRICES_FILE.exists():
        with PRICES_FILE.open("r", newline="", encoding="utf-8-sig") as handle:
            for row in csv.DictReader(handle):
                sym = row["ticker"].strip()
                if sym not in target_symbols:
                    continue
                row_date = row["date"].strip()
                for act in actions:
                    if act["symbol"].strip() == sym and row_date < act["ex_date"].strip():
                        affected_counts[(sym, act["action_type"].strip(), act["ex_date"].strip())] += 1

    detailed_rows = []
    for act in actions:
        sym = act["symbol"].strip()
        kind = act["action_type"].strip()
        ex_date = act["ex_date"].strip()
        meta = raw_meta.get((sym, kind, ex_date), {})
        status = act["status"].strip()
        ver_status = (
            "SOURCE_VERIFIED"
            if status == "SOURCE_VERIFIED"
            else "NSE_RAW_EXPORT_UNVERIFIED_INDEPENDENTLY"
        )
        methodology = (
            "bonus: (new_shares + existing_shares) / existing_shares"
            if kind == "bonus"
            else "split: old_face_value / new_face_value"
        )
        detailed_rows.append({
            "symbol": sym,
            "company_name": meta.get("company_name", "UNKNOWN_IN_RAW_EXPORT"),
            "action_type": kind,
            "announcement_date": "NOT_IN_RAW_NSE_EXPORT",
            "ex_date": ex_date,
            "record_date": meta.get("record_date", "NOT_IN_RAW_EXPORT"),
            "ratio": act["ratio"].strip(),
            "adjustment_factor": act["adjustment_factor"].strip(),
            "methodology": methodology,
            "source_purpose": act["source_purpose"].strip(),
            "primary_source_ref": meta.get("primary_source_ref", "MANUAL_OR_EXTERNAL_SOURCE"),
            "affected_historical_records": affected_counts[(sym, kind, ex_date)],
            "verification_status": ver_status,
        })

    fieldnames = [
        "symbol", "company_name", "action_type", "announcement_date",
        "ex_date", "record_date", "ratio", "adjustment_factor",
        "methodology", "source_purpose", "primary_source_ref",
        "affected_historical_records", "verification_status",
    ]
    with DETAILED_OUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(detailed_rows)

    print(f"Wrote {len(detailed_rows)} detailed corporate-action records to {DETAILED_OUT}")


if __name__ == "__main__":
    main()
