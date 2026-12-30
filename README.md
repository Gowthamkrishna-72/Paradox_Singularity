# Paradox_Singularity
Singularity - Genesis 2.0 (~by "Team Paradox")

## Overview
Fintech quantitative research, NSE historical market-data pipeline, C++14 matching engine, C++14 backtester, and simulation-only trading bots. See [ARCHITECTURE.md](ARCHITECTURE.md), [VALIDATION.md](VALIDATION.md), [PROGRESS.md](PROGRESS.md), and [TEAM.md](TEAM.md).

## Components
- `data/` — NSE BhavCopy pipeline (2021–2026), SQLite reconciliation, quality checks, and corporate-action engine (Python)
- `exchange/` — Week 1 order book (`Week1/`) and hardened C++14 `OrderBook` engine (`engine/`)
- `backtester/` — Week 1 demo (`Week1/`) and hardened C++14 `Backtester` & CLI (`engine/`)
- `research/` — Technical indicators, causal signal generators, strategy evaluation, and C++ CLI integration (Python)
- `bots/` — Risk manager and simulation-only trading bots (Python)
- `tests/` — Automated Python unit and integration tests

## Setup & Verification

### Prerequisites
- Python 3.10+ (standard library only)
- `g++` (MinGW GCC 6.3.0+ with `-std=c++14`)

### Build & Run C++ Tests
```powershell
g++ -std=c++14 -O2 -Wall -Wextra exchange\engine\test_exchange.cpp -o exchange\engine\test_exchange.exe
.\exchange\engine\test_exchange.exe

g++ -std=c++14 -O2 -Wall -Wextra backtester\engine\test_backtester.cpp -o backtester\engine\test_backtester.exe
.\backtester\engine\test_backtester.exe

g++ -std=c++14 -O2 -Wall -Wextra backtester\engine\main.cpp -o backtester\engine\backtester_cli.exe
```

### Run Python Tests & Data Validators
```powershell
python data\scripts\test_corporate_adjustments.py
python -m unittest discover -s tests -v
python data\scripts\validate_data.py
python data\scripts\validate_historical_full.py
```

## Development
All changes must be submitted through Pull Requests. Direct commits to `main` are not allowed.
