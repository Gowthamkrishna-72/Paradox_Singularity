# Bots Component

Simulation-only trading bots and risk management (**no live trading or real-money execution**).

## Language & Runtime
- **Python 3.10+** (standard library only)

## Modules
- `risk_manager.py` — `RiskLimits` (`max_position_fraction=0.95`, `max_drawdown_pct=20.0`, `fee_rate=0.001`) and `RiskManager` enforcing position sizing, cash checks, and drawdown circuit breakers.
- `strategy_bots.py` — `BaseBot`, `SmaCrossoverBot`, `MeanReversionBot`, `SimulatedFill`, `SimulationResult`, and `SimulationRunner`.
- `__init__.py` — Package exports.

## Notes on Parity with C++ Backtester
By default, `SimulationRunner` enforces `RiskLimits(max_position_fraction=0.95, max_drawdown_pct=20.0, fee_rate=0.001)`, whereas `backtester/engine/backtester.hpp` allocates 100% of available cash with no drawdown halt. Passing `RiskLimits(max_position_fraction=1.0, max_drawdown_pct=1e9, fee_rate=0.001)` reproduces the C++ backtester rules identically (verified on `RELIANCE`: `97,033.2672` vs `97,033.2673`, 41 fills/trades).
