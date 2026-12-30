# Backtester Component

Historical strategy backtesting engines and CLI.

## Language & Runtime
- **C++17 / C++14** (standard library only; no external dependencies)

## Structure
- `Week1/` — Week 1 accounting loop lab (`run.cpp`, `lab_prices.csv`, `actual.txt`, `README.md`, `VALIDATION.md`).
- `engine/` — Hardened header-only backtester (`backtester.hpp`), CLI (`main.cpp`), and unit test suite (`test_backtester.cpp`, 4 suites).

## Build & Test
```powershell
g++ -std=c++17 -O2 -Wall -Wextra backtester\engine\test_backtester.cpp -o backtester\engine\test_backtester.exe
.\backtester\engine\test_backtester.exe

g++ -std=c++17 -O2 -Wall -Wextra backtester\engine\main.cpp -o backtester\engine\backtester_cli.exe
.\backtester\engine\backtester_cli.exe --csv data\processed\historical_ohlcv.csv --ticker RELIANCE --strategy sma --cash 100000
```

## Strategy Assumptions
- `sma`: 5/20 prior-bar close SMAs, fills at next-bar `open`, 100% cash allocation, 0.1% fee rate, no drawdown circuit breaker.
- `mean_rev`: 20-bar rolling z-score (`entry_z=-1.5`, exit `z >= 0`), fills at next-bar `open`.
- `buy_hold`: buys on bar 0 close and holds.
