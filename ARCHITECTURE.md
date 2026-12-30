# Paradox Singularity — System Architecture

## Overview

Paradox Singularity is a modular quantitative research, market-data, matching-engine, and simulation backtesting system built with Python 3 and C++14.

## End-to-End Workflow

```text
NSE BhavCopy Archives (data/raw/)
  └─> Extraction & Bulk Consolidation (data/scripts/process_historical_bhavcopy_bulk.py)
        └─> Unadjusted Dataset (data/processed/historical_2021_2026/historical_prices_2021_2026.csv)
              ├─> Structural & Calendar Validation (validate_historical_full.py)
              ├─> SQLite Source-to-Output Reconciliation (reconcile_historical_sources.py)
              ├─> Daily Quality & Flag Investigation (validate_historical_quality.py, analyze_quality_flags.py)
              └─> Corporate-Action Engine (corporate_actions_engine.py)
                    └─> Traceable Adjusted Dataset (adjusted_historical_prices_2021_2026.csv)
                          └─> Research & Signals (research/)
                                └─> Risk-Managed Simulation Bots (bots/) & C++ Backtester (backtester/engine/)
```

## Module Responsibilities

- `data/`: NSE BhavCopy ingestion (Legacy + UDiFF), trading calendar validation, SQLite reconciliation (`historical_reconciliation.sqlite`), daily quality checks, corporate-action factor calculation (splits, bonus, rights TERP, price-only vs total-return dividends), and second-source verification interface (`verify_second_source.py`).
- `exchange/Week1/` & `exchange/engine/`: Week 1 baseline order book (`book.cpp`) and hardened C++14 `OrderBook` (`order_book.hpp`) supporting LIMIT/MARKET orders, $O(1)$ cancel/modify, depth snapshots, invariant checks, and trade history.
- `backtester/Week1/` & `backtester/engine/`: Week 1 baseline (`run.cpp`) and hardened C++14 `Backtester` (`backtester.hpp`, `backtester_cli.exe`) supporting CSV ingestion, configurable fees/slippage, realized/unrealized P&L, Sharpe ratio, max drawdown, and win rate.
- `research/`: Market indicators (`market_analysis.py`), causal signal generators (`signal_generator.py`), and performance evaluation + C++ CLI integration (`strategy_evaluator.py`).
- `bots/`: Simulation-only risk management (`risk_manager.py`, position sizing & drawdown circuit breaker) and paper-trading bots (`strategy_bots.py`). No live brokerage execution is implemented.
- `tests/`: Automated Python unit and end-to-end integration tests.

## Backtester Assumptions & Limitations

1. **Execution**: Signals computed strictly from prior closed bars (`i - 1` and earlier) execute at bar `i` open (or bar `0` close for Buy-and-Hold), preventing look-ahead bias.
2. **Liquidity**: Assumes fills at reference price plus/minus configured slippage without order-book market impact.
3. **Survivorship**: The 2021–2026 consolidated dataset contains all 3,399 NSE EQ tickers present in daily BhavCopy files; universe-filtered strategies should account for listing/delisting dates.
4. **Corporate Actions**: `historical_prices_2021_2026.csv` is unadjusted; `adjusted_historical_prices_2021_2026.csv` adjusts using the 18 recorded actions in `corporate_actions.csv` (2 `SOURCE_VERIFIED`, 16 `NSE_RAW_EXPORT_UNVERIFIED_INDEPENDENTLY`).
