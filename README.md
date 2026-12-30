# Paradox_Singularity
Singularity - Genesis 2.0 (~by "Team Paradox")

## Overview
Fintech quantitative research, NSE historical market-data pipeline, C++ matching engine, C++ backtester, and simulation-only trading bots (**no live trading or real-money execution**). See [ARCHITECTURE.md](ARCHITECTURE.md), [VALIDATION.md](VALIDATION.md), [PROGRESS.md](PROGRESS.md), and [TEAM.md](TEAM.md).

## Components
- `data/` — NSE BhavCopy pipeline (2021–2026 Legacy + UDiFF), SQLite reconciliation, quality checks, and corporate-action engine (Python)
- `exchange/` — Week 1 order book (`Week1/`) and hardened C++ `OrderBook` engine (`engine/`)
- `backtester/` — Week 1 demo (`Week1/`) and hardened C++ `Backtester` & CLI (`engine/`)
- `research/` — Technical indicators, causal signal generators, strategy evaluation, and C++ CLI integration (Python)
- `bots/` — Risk manager and simulation-only trading bots (Python)
- `tests/` — Automated Python unit and integration tests

## Setup & Verification

### Prerequisites
- Python 3.10+ (`pytest>=8.0` for tests; standard library only for runtime)
- `g++` (supports `-std=c++17` and `-std=c++14`)

### Build Unified Historical Dataset (Legacy + UDiFF)
```powershell
python data\scripts\build_unified_historical_ohlcv.py
```
Consolidates all raw Legacy (`2021-12-27`–`2024-07-05`) and UDiFF (`2024-07-08`–`2026-12-24`) NSE BhavCopy CSVs into `data/processed/historical_ohlcv.csv` (`2,494,000` EQ records, `1,233` trading dates, `3,399` tickers).

### Build & Run C++ Tests
```powershell
g++ -std=c++17 -O2 -Wall -Wextra exchange\engine\test_exchange.cpp -o exchange\engine\test_exchange.exe
.\exchange\engine\test_exchange.exe

g++ -std=c++17 -O2 -Wall -Wextra backtester\engine\test_backtester.cpp -o backtester\engine\test_backtester.exe
.\backtester\engine\test_backtester.exe

g++ -std=c++17 -O2 -Wall -Wextra backtester\engine\main.cpp -o backtester\engine\backtester_cli.exe
```

### Run Python Tests & Workflow
```powershell
python -m pytest -q
python research\run_workflow.py --csv data\processed\historical_ohlcv.csv --ticker RELIANCE --strategy sma --cash 100000
```

## Horizon Submission Entrypoints (`horizon.yaml`)
All 5 commands are wired with zero placeholders:
- `strategy`: `python strategy/main.py --data {prices} --out {weights}` (causal SMA-20 momentum, `0 <= w <= 0.20`, `sum <= 1.0`)
- `backtest`: `python backtester/main.py --prices {prices} --weights {weights} --cash {cash} --cost {cost} --out {out}`
- `engine`: `python exchange/main.py --port {port}` (multi-client NDJSON TCP FIFO exchange; see `docs/contract2_v1.md`)
- `bot`: `python bots/main.py --host {host} --port {port}` (inventory-aware market maker with strict `±100` limit)

## Known Limitations
- **Contract 2 spec (`docs/contract2_v1.md`)**: Provisional local spec created from Guide 02 and the Submission Guide because the official Starter Pack file was unavailable. Reconcile exact JSON field names against the official Starter Pack spec before final scoring.
- **Docker**: `Dockerfile` has not yet been built locally because Docker is not installed on the current workstation.
- **Corporate actions**: 18 tracked corporate actions are source-verified; full 3,399-ticker expansion remains follow-up work.

## Development
All changes must be submitted through Pull Requests (`week1` -> `main`, PR #2). Direct commits to `main` are not allowed.
