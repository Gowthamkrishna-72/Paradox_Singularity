"""Corporate-action factor calculation and traceable 2021-2026 OHLCV adjustment."""

import csv
import os
import re
import tempfile
from collections import defaultdict
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Dict, List, Optional, Tuple


UNADJUSTED_INPUT = Path("data/processed/historical_2021_2026/historical_prices_2021_2026.csv")
CORPORATE_ACTIONS_FILE = Path("data/corporate_actions/processed/corporate_actions.csv")
ADJUSTED_OUTPUT = Path("data/processed/historical_2021_2026/adjusted_historical_prices_2021_2026.csv")
AUDIT_LOG_OUTPUT = Path("data/logs/corporate_action_adjustment_log_2021_2026.csv")


def calculate_action_factor(
    action_type: str,
    ratio: str = "",
    cum_price: Optional[Decimal] = None,
    subscription_price: Optional[Decimal] = None,
    dividend_amount: Optional[Decimal] = None,
    total_return: bool = False,
) -> Decimal:
    """Calculate corporate-action adjustment factor.

    - bonus (new:existing): (new + existing) / existing
    - split (old_fv:new_fv): old_fv / new_fv
    - rights (new:existing with cum_price & subscription_price): P_cum / TERP
    - dividend: 1 (price-only) or P_cum / (P_cum - D) (total-return)
    """
    kind = action_type.strip().lower()

    if kind in ("bonus", "split"):
        match = re.fullmatch(r"(\d+):(\d+)", ratio.strip())
        if not match:
            raise ValueError(f"Invalid {kind} ratio: {ratio}")
        first = Decimal(match.group(1))
        second = Decimal(match.group(2))
        if first <= 0 or second <= 0:
            raise ValueError(f"Non-positive {kind} ratio: {ratio}")
        return ((first + second) / second) if kind == "bonus" else (first / second)

    if kind == "rights":
        match = re.fullmatch(r"(\d+):(\d+)", ratio.strip())
        if not match:
            raise ValueError(f"Invalid rights ratio: {ratio}")
        new_shares = Decimal(match.group(1))
        existing_shares = Decimal(match.group(2))
        if new_shares <= 0 or existing_shares <= 0:
            raise ValueError(f"Non-positive rights ratio: {ratio}")
        if cum_price is None or subscription_price is None or cum_price <= 0 or subscription_price < 0:
            raise ValueError("Rights issue requires positive cum_price and non-negative subscription_price")
        if subscription_price >= cum_price:
            return Decimal("1")
        terp = (existing_shares * cum_price + new_shares * subscription_price) / (existing_shares + new_shares)
        return cum_price / terp

    if kind == "dividend":
        if dividend_amount is None or dividend_amount < 0:
            raise ValueError("Dividend amount must be non-negative")
        if not total_return or dividend_amount == 0:
            return Decimal("1")
        if cum_price is None or cum_price <= dividend_amount:
            raise ValueError("Total-return dividend requires cum_price > dividend_amount")
        return cum_price / (cum_price - dividend_amount)

    raise ValueError(f"Unsupported corporate action type: {action_type}")


def load_corporate_actions(path: Path = CORPORATE_ACTIONS_FILE) -> Dict[str, List[dict]]:
    actions: Dict[str, List[dict]] = defaultdict(list)
    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            symbol = row["symbol"].strip()
            ex_date = datetime.strptime(row["ex_date"].strip(), "%Y-%m-%d").date()
            factor = calculate_action_factor(row["action_type"], row["ratio"])
            recorded = row.get("adjustment_factor", "").strip()
            if recorded and abs(Decimal(recorded) - factor) > Decimal("0.000001"):
                raise ValueError(f"Factor mismatch for {symbol} on {ex_date}")
            actions[symbol].append({
                "ex_date": ex_date,
                "factor": factor,
                "action_type": row["action_type"].strip(),
                "ratio": row["ratio"].strip(),
                "source_purpose": row.get("source_purpose", "").strip(),
                "status": row.get("status", "UNVERIFIED").strip(),
            })

    for symbol in actions:
        actions[symbol].sort(key=lambda item: item["ex_date"])
    return actions


def apply_2021_2026_adjustments(
    input_path: Path = UNADJUSTED_INPUT,
    output_path: Path = ADJUSTED_OUTPUT,
    audit_path: Path = AUDIT_LOG_OUTPUT,
) -> Tuple[int, int]:
    """Generate separate traceable adjusted dataset without altering unadjusted input."""
    if not input_path.exists():
        raise FileNotFoundError(f"Unadjusted input not found: {input_path}")

    actions = load_corporate_actions()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    audit_path.parent.mkdir(parents=True, exist_ok=True)

    total_rows = 0
    adjusted_rows = 0
    audit_entries = []

    out_tmp = None
    audit_tmp = None
    quant = Decimal("0.0001")

    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="", dir=output_path.parent, suffix=".tmp", delete=False
        ) as out_f:
            out_tmp = Path(out_f.name)
            writer = csv.DictWriter(
                out_f,
                fieldnames=[
                    "date", "ticker", "open", "high", "low", "close",
                    "volume", "adjustment_factor", "verification_status"
                ],
            )
            writer.writeheader()

            with input_path.open("r", newline="", encoding="utf-8-sig") as in_f:
                reader = csv.DictReader(in_f)
                for row in reader:
                    total_rows += 1
                    ticker = row["ticker"].strip()
                    date_str = row["date"].strip()
                    ticker_actions = actions.get(ticker)

                    cum_factor = Decimal("1")
                    statuses = []
                    applied = []

                    if ticker_actions:
                        row_date = datetime.strptime(date_str, "%Y-%m-%d").date()
                        for act in ticker_actions:
                            if row_date < act["ex_date"]:
                                cum_factor *= act["factor"]
                                statuses.append(act["status"])
                                applied.append(f"{act['action_type']}:{act['ratio']}")

                    if cum_factor == Decimal("1"):
                        writer.writerow({
                            "date": date_str,
                            "ticker": ticker,
                            "open": row["open"],
                            "high": row["high"],
                            "low": row["low"],
                            "close": row["close"],
                            "volume": row["volume"],
                            "adjustment_factor": "1",
                            "verification_status": "UNADJUSTED",
                        })
                    else:
                        adjusted_rows += 1
                        ver_status = (
                            "SOURCE_VERIFIED"
                            if all(s == "SOURCE_VERIFIED" for s in statuses)
                            else "VALIDATED_FORMAT_UNVERIFIED_SOURCE"
                        )
                        adj_open = (Decimal(row["open"]) / cum_factor).quantize(quant, rounding=ROUND_HALF_UP)
                        adj_high = (Decimal(row["high"]) / cum_factor).quantize(quant, rounding=ROUND_HALF_UP)
                        adj_low = (Decimal(row["low"]) / cum_factor).quantize(quant, rounding=ROUND_HALF_UP)
                        adj_close = (Decimal(row["close"]) / cum_factor).quantize(quant, rounding=ROUND_HALF_UP)
                        adj_vol = int((Decimal(row["volume"]) * cum_factor).to_integral_value(rounding=ROUND_HALF_UP))

                        writer.writerow({
                            "date": date_str,
                            "ticker": ticker,
                            "open": str(adj_open),
                            "high": str(adj_high),
                            "low": str(adj_low),
                            "close": str(adj_close),
                            "volume": str(adj_vol),
                            "adjustment_factor": f"{cum_factor:.10f}".rstrip("0").rstrip("."),
                            "verification_status": ver_status,
                        })
                        audit_entries.append({
                            "date": date_str,
                            "ticker": ticker,
                            "actions_applied": ";".join(applied),
                            "cumulative_factor": f"{cum_factor:.10f}".rstrip("0").rstrip("."),
                            "raw_close": row["close"],
                            "adjusted_close": str(adj_close),
                            "verification_status": ver_status,
                        })

        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="", dir=audit_path.parent, suffix=".tmp", delete=False
        ) as aud_f:
            audit_tmp = Path(aud_f.name)
            aud_writer = csv.DictWriter(
                aud_f,
                fieldnames=[
                    "date", "ticker", "actions_applied", "cumulative_factor",
                    "raw_close", "adjusted_close", "verification_status"
                ],
            )
            aud_writer.writeheader()
            aud_writer.writerows(audit_entries)

        os.replace(out_tmp, output_path)
        out_tmp = None
        os.replace(audit_tmp, audit_path)
        audit_tmp = None
    finally:
        for tmp in (out_tmp, audit_tmp):
            if tmp and tmp.exists():
                tmp.unlink()

    return total_rows, adjusted_rows


if __name__ == "__main__":
    total, adjusted = apply_2021_2026_adjustments()
    print(f"Total rows processed: {total:,}")
    print(f"Rows adjusted: {adjusted:,}")
    print(f"Output: {ADJUSTED_OUTPUT}")
    print(f"Audit log: {AUDIT_LOG_OUTPUT}")
