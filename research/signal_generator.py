"""Signal generation functions for strategy research."""

import math
from typing import List

from research.market_analysis import rolling_sma


def sma_crossover_signals(closes: List[float], short_window: int = 5, long_window: int = 20) -> List[str]:
    """Generate BUY / SELL / HOLD signals using causal SMA crossover (uses prior bar)."""
    if short_window <= 0 or long_window <= short_window:
        raise ValueError("Require 0 < short_window < long_window")

    short_sma = rolling_sma(closes, short_window)
    long_sma = rolling_sma(closes, long_window)
    signals: List[str] = []

    for i in range(len(closes)):
        if i == 0 or short_sma[i - 1] is None or long_sma[i - 1] is None:
            signals.append("HOLD")
            continue
        if short_sma[i - 1] > long_sma[i - 1]:
            signals.append("BUY")
        elif short_sma[i - 1] < long_sma[i - 1]:
            signals.append("SELL")
        else:
            signals.append("HOLD")

    return signals


def mean_reversion_signals(closes: List[float], window: int = 20, entry_z: float = -1.5) -> List[str]:
    """Generate BUY / SELL / HOLD signals using causal rolling z-score."""
    if window <= 1:
        raise ValueError("window must be > 1")

    signals: List[str] = []
    for i in range(len(closes)):
        if i < window:
            signals.append("HOLD")
            continue
        hist = closes[i - window : i]
        mean = sum(hist) / window
        var = sum((x - mean) ** 2 for x in hist) / window
        stdev = math.sqrt(var)
        if stdev <= 1e-9:
            signals.append("HOLD")
            continue
        z = (closes[i - 1] - mean) / stdev
        if z <= entry_z:
            signals.append("BUY")
        elif z >= 0.0:
            signals.append("SELL")
        else:
            signals.append("HOLD")

    return signals
