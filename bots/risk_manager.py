"""Risk management controls for simulated trading bots (no live execution)."""

from dataclasses import dataclass


@dataclass(frozen=True)
class RiskLimits:
    max_position_fraction: float = 0.95
    max_drawdown_pct: float = 20.0
    fee_rate: float = 0.001


@dataclass(frozen=True)
class RiskDecision:
    approved: bool
    quantity: int
    reason: str


class RiskManager:
    """Enforces position sizing, cash checks, and drawdown circuit breakers."""

    def __init__(self, limits: RiskLimits | None = None):
        self.limits = limits or RiskLimits()

    def size_buy_order(
        self,
        cash: float,
        current_shares: int,
        price: float,
        equity: float,
        peak_equity: float,
    ) -> RiskDecision:
        if price <= 0 or cash <= 0 or equity <= 0:
            return RiskDecision(False, 0, "Invalid portfolio or price state")

        drawdown_pct = ((peak_equity - equity) / peak_equity) * 100.0 if peak_equity > 0 else 0.0
        if drawdown_pct >= self.limits.max_drawdown_pct:
            return RiskDecision(False, 0, f"Drawdown circuit breaker triggered ({drawdown_pct:.2f}%)")

        if current_shares > 0:
            return RiskDecision(False, 0, "Position already open")

        max_notional = min(cash / (1.0 + self.limits.fee_rate), equity * self.limits.max_position_fraction)
        qty = int(max_notional // price)
        if qty <= 0:
            return RiskDecision(False, 0, "Insufficient cash for 1 share")

        return RiskDecision(True, qty, "Approved")
