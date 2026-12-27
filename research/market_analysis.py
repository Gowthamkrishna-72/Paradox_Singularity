"""Market analysis utilities for historical OHLCV datasets."""

import csv
import math
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional


@dataclass(frozen=True)
class PriceBar:
    date: str
    ticker: str
    open: float
    high: float
    low: float
    close: float
    volume: int


def load_ticker_bars(csv_path: str | Path, ticker: str) -> List[PriceBar]:
    """Load and chronologically sort OHLCV bars for a single ticker."""
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"Price CSV not found: {path}")

    bars: List[PriceBar] = []
    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            if row["ticker"].strip() != ticker:
                continue
            bars.append(
                PriceBar(
                    date=row["date"].strip(),
                    ticker=ticker,
                    open=float(row["open"]),
                    high=float(row["high"]),
                    low=float(row["low"]),
                    close=float(row["close"]),
                    volume=int(row["volume"]),
                )
            )

    bars.sort(key=lambda b: b.date)
    return bars


def simple_returns(closes: List[float]) -> List[float]:
    """Compute period-over-period simple returns."""
    if len(closes) < 2:
        return []
    return [(closes[i] - closes[i - 1]) / closes[i - 1] for i in range(1, len(closes))]


def rolling_sma(values: List[float], window: int) -> List[Optional[float]]:
    """Compute simple moving average with None for warm-up bars."""
    if window <= 0:
        raise ValueError("window must be positive")
    result: List[Optional[float]] = []
    running_sum = 0.0
    for idx, val in enumerate(values):
        running_sum += val
        if idx >= window:
            running_sum -= values[idx - window]
        if idx + 1 < window:
            result.append(None)
        else:
            result.append(running_sum / window)
    return result


def rolling_rsi(closes: List[float], period: int = 14) -> List[Optional[float]]:
    """Compute Wilder-style RSI."""
    if period <= 0:
        raise ValueError("period must be positive")
    if not closes:
        return []
    result: List[Optional[float]] = [None] * len(closes)
    if len(closes) <= period:
        return result

    gains = 0.0
    losses = 0.0
    for i in range(1, period + 1):
        diff = closes[i] - closes[i - 1]
        if diff >= 0:
            gains += diff
        else:
            losses -= diff

    avg_gain = gains / period
    avg_loss = losses / period
    result[period] = 100.0 if avg_loss == 0 else 100.0 - (100.0 / (1.0 + avg_gain / avg_loss))

    for i in range(period + 1, len(closes)):
        diff = closes[i] - closes[i - 1]
        gain = max(diff, 0.0)
        loss = max(-diff, 0.0)
        avg_gain = (avg_gain * (period - 1) + gain) / period
        avg_loss = (avg_loss * (period - 1) + loss) / period
        result[i] = 100.0 if avg_loss == 0 else 100.0 - (100.0 / (1.0 + avg_gain / avg_loss))

    return result


def rolling_volatility(closes: List[float], window: int = 20, annualize: bool = True) -> List[Optional[float]]:
    """Compute rolling standard deviation of simple returns."""
    rets = simple_returns(closes)
    out: List[Optional[float]] = [None]
    for i in range(len(rets)):
        if i + 1 < window:
            out.append(None)
            continue
        slice_r = rets[i + 1 - window : i + 1]
        mean = sum(slice_r) / window
        var = sum((r - mean) ** 2 for r in slice_r) / max(window - 1, 1)
        vol = math.sqrt(var)
        if annualize:
            vol *= math.sqrt(252.0)
        out.append(vol)
    return out
