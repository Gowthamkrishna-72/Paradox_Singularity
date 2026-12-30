# Paradox Singularity — Persistent Project Progress

Last Updated: 2026-12-30

## Completed Tasks

- [x] **2021–2026 Historical Consolidation**: 1,233 BhavCopy files (`623` Legacy, `610` UDiFF), `2,494,000` EQ records, `3,399` tickers, `1,233` trading sessions (`2021-12-27` to `2026-12-24`).
- [x] **Unified Historical OHLCV Builder Fix (2026-12-30)**: Upgraded `data/scripts/build_unified_historical_ohlcv.py` to support both Legacy and UDiFF schemas with numeric/date validation, malformed-row reporting, duplicate-conflict detection, safe backup, and atomic writes. Rebuilt `data/processed/historical_ohlcv.csv` from `1,240` raw CSVs (`629` Legacy, `611` UDiFF, `0` skipped, `0` malformed, `14,275` identical duplicates deduplicated, `0` conflicts) -> `2,494,000` EQ records, `1,233` dates (`2021-12-27` to `2026-12-24`), `3,399` tickers. Original 58.5 MB file backed up to `data/processed/historical_ohlcv.csv.bak` (both excluded from Git via `.gitignore`).
- [x] **Python vs. C++ Backtester Parity Verified (2026-12-30)**: Confirmed both implementations share identical SMA 5/20 prior-bar signal rules, `open` fills, `0.001` fee rate, and `close` equity marking. The `RELIANCE` difference (`79,936.79` / `30` fills vs. `97,033.27` / `41` trades) is strictly caused by Python's default `RiskLimits(max_position_fraction=0.95, max_drawdown_pct=20.0)` vs. C++'s 100% cash allocation and no drawdown halt. With matching limits (`max_position_fraction=1.0`, `max_drawdown_pct=1e9`), Python returns `97,033.2672` (`41` fills). Added regression tests in `tests/test_unified_ohlcv_and_parity.py`.
- [x] **Horizon Contract 2 Provisional Spec, Exchange & Bot Wired (2026-12-30)**: Created provisional `docs/contract2_v1.md` from Guide 02 + Submission Guide, implemented multi-client NDJSON TCP FIFO exchange (`exchange/main.py`, `--port`, >=4 concurrent connections) and inventory-aware market-making bot (`bots/main.py`, `--host`, `--port`, strict `±100` limit), wired all 5 commands into `horizon.yaml` (0 placeholders remaining), and added integration tests (`tests/test_contract2_exchange_and_bot.py`).
- [x] **Horizon Contract 1 CLIs Wired (2026-12-30)**: Implemented `strategy/main.py` (`--data`, `--out`, causal SMA-20 momentum, `0 <= w <= 0.20`, `sum <= 1.0` floored to 6 decimals, zero look-ahead) and `backtester/main.py` (`--prices`, `--weights`, `--cash`, `--cost`, `--out`, daily open rebalancing & close equity mark). Wired both into `horizon.yaml` and added `tests/test_horizon_clis.py`.
- [x] **Component Docs & Dockerfile Cleanup (2026-12-30)**: Updated `README.md`, `bots/README.md`, `research/README.md`, `exchange/README.md`, `backtester/README.md`, and `Dockerfile` (Linux binary names without `.exe`, runs both C++ test suites). Updated `research/strategy_evaluator.py` and `research/run_workflow.py` to support both `backtester_cli` (Linux) and `backtester_cli.exe` (Windows) and run without manually setting `PYTHONPATH`.
- [x] **Full Structural & Calendar Validation**: `validate_historical_full.py` PASS (`0` duplicates, `0` errors).
- [x] **SQLite Source-to-Output Reconciliation**: `reconcile_historical_sources.py` PASS (`2,494,000` keys, `12,470,000` field comparisons, `0` mismatches, `PRAGMA integrity_check = ok`).
- [x] **Daily Quality Check & Flag Investigation**: `validate_historical_quality.py` + `analyze_quality_flags.py` categorized all `2,179` >20% move flags (`1,366` multi-session gaps, `396` corporate-action ex-dates, `272` exact 20% circuit moves, `119` single-day drops >20%, `26` single-day gains >20%; `0` zero-volume rows).
- [x] **Corporate-Action Engine & Detailed Audit Table**: All 18 recorded actions in `corporate_actions.csv` independently confirmed via public NSE/BSE/issuer sources + ex-date price-ratio cross-check (`SOURCE_VERIFIED`, including `COCHINSHIP` hitting +20% upper circuit on 2024-01-10 2:1 split ex-date). Regenerated `adjusted_historical_prices_2021_2026.csv` (`12,807` adjusted rows, idempotent) and `corporate_actions_detailed.csv`.
- [x] **Second-Source Verification Interface**: `verify_second_source.py` + unit tests (`test_second_source_verifier.py`).
- [x] **Hardened C++14 Exchange & Backtester Engines**: `exchange/engine/order_book.hpp` (4/4 test suites pass), `backtester/engine/backtester.hpp` & `backtester_cli.exe` (4/4 test suites pass), Week 1 exchange (7/7 tests pass).
- [x] **Research & Simulation Bots**: `research/` (including `run_workflow.py` CLI verified on 1,233-bar 5-year `RELIANCE` adjusted series) and `bots/` modules with end-to-end integration tests (`tests/` 11/11 tests pass).
- [x] **Git Hygiene & Security Scan**: Removed obsolete `.tmp` and `*_before_*` snapshots, updated `.gitignore`, verified 0 hardcoded secrets/live-trading imports, committed checkpoints on `week1`.

## Pending Tasks

- [ ] Reconcile provisional `docs/contract2_v1.md` JSON field names against the official Starter Pack spec when available.
- [ ] Run `docker build` verification on a machine with Docker installed (confirmed not installed here).
- [ ] Expand 2021–2026 corporate-action coverage beyond the 18 tracked universe events to all 3,399 tickers (as needed for full-market backtesting).
- [ ] Review working-tree `exchange/Week1/` diff, commit finalized changes on `week1`, push to `origin`, and complete PR #2 review/merge into `main`.

## Blocked Tasks

- **Independent Second-Source Price Verification**: Blocked because `data/processed/second_source_prices.csv` is not available from an external data provider.

## Outstanding Risks

- Backtesting on `adjusted_historical_prices_2021_2026.csv` currently reflects only the 18 recorded corporate actions in `corporate_actions.csv`; other tickers with splits/bonuses in 2021–2026 remain unadjusted until verified and added.
