"""Simulation-only strategy bots and paper-execution runner."""

from dataclasses import dataclass
from typing import List

from bots.risk_manager import RiskLimits, RiskManager
from research.market_analysis import PriceBar
from research.signal_generator import mean_reversion_signals, sma_crossover_signals


@dataclass(frozen=True)
class SimulatedFill:
    date: str
    ticker: str
    side: str
    quantity: int
    price: float
    fee: float


@dataclass(frozen=True)
class SimulationResult:
    ticker: str
    initial_cash: float
    final_equity: float
    fills: List[SimulatedFill]
    equity_curve: List[float]


class BaseBot:
    def generate_signals(self, bars: List[PriceBar]) -> List[str]:
        raise NotImplementedError


class SmaCrossoverBot(BaseBot):
    def __init__(self, short_window: int = 5, long_window: int = 20):
        self.short_window = short_window
        self.long_window = long_window

    def generate_signals(self, bars: List[PriceBar]) -> List[str]:
        return sma_crossover_signals([b.close for b in bars], self.short_window, self.long_window)


class MeanReversionBot(BaseBot):
    def __init__(self, window: int = 20, entry_z: float = -1.5):
        self.window = window
        self.entry_z = entry_z

    def generate_signals(self, bars: List[PriceBar]) -> List[str]:
        return mean_reversion_signals([b.close for b in bars], self.window, self.entry_z)


class SimulationRunner:
    """Runs a BaseBot in paper/simulation mode with RiskManager enforcement."""

    def __init__(self, initial_cash: float = 100000.0, limits: RiskLimits | None = None):
        if initial_cash <= 0:
            raise ValueError("initial_cash must be positive")
        self.initial_cash = initial_cash
        self.risk = RiskManager(limits)

    def run(self, bot: BaseBot, bars: List[PriceBar]) -> SimulationResult:
        if not bars:
            raise ValueError("bars must not be empty")

        signals = bot.generate_signals(bars)
        cash = self.initial_cash
        shares = 0
        peak_equity = self.initial_cash
        fills: List[SimulatedFill] = []
        equity_curve: List[float] = []

        for bar, signal in zip(bars, signals):
            equity_before = cash + shares * bar.open
            if signal == "BUY":
                decision = self.risk.size_buy_order(cash, shares, bar.open, equity_before, peak_equity)
                if decision.approved:
                    notional = decision.quantity * bar.open
                    fee = notional * self.risk.limits.fee_rate
                    cash -= notional + fee
                    shares += decision.quantity
                    fills.append(SimulatedFill(bar.date, bar.ticker, "BUY", decision.quantity, bar.open, fee))
            elif signal == "SELL" and shares > 0:
                notional = shares * bar.open
                fee = notional * self.risk.limits.fee_rate
                cash += notional - fee
                fills.append(SimulatedFill(bar.date, bar.ticker, "SELL", shares, bar.open, fee))
                shares = 0

            equity = cash + shares * bar.close
            if equity > peak_equity:
                peak_equity = equity
            equity_curve.append(equity)

        return SimulationResult(
            ticker=bars[0].ticker,
            initial_cash=self.initial_cash,
            final_equity=equity_curve[-1],
            fills=fills,
            equity_curve=equity_curve,
        )
