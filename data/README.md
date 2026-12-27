# Data Component

## Purpose

This component handles stock market data collection, cleaning, processing, corporate-action adjustments and validation.

**Language:** Python

## Project Structure

- `config/` - Stock universe and ticker mappings.
- `corporate_actions/` - Raw and processed corporate-action records.
- `logs/` - Download and adjustment audit logs.
- `output/` - Data processing outputs.
- `processed/` - Cleaned and adjusted datasets.
- `raw/` - Original downloaded market data.
- `scripts/` - Data processing, adjustment and validation scripts.

## Historical Data Notes

- Historical NSE Bhavcopy data uses the legacy format before 8 July 2024.
- NSE introduced the UDiFF Bhavcopy format from 8 July 2024.
- Both formats are supported by `scripts/process_bhavcopy_formats.py`.
- The historical universe check identified one exception: TMPV.
- TMPV is a post-demerger security. Historical TATAMOTORS records are preserved separately and are not automatically mapped to TMPV.
- Historical universe exceptions are recorded in `processed/historical_universe_exceptions.csv`.

## Corporate Actions

The corporate-action processing system supports:

- Bonus issues.
- Stock splits.
- Corporate-action adjustment factors.
- Cumulative adjustments for multiple actions.
- Historical OHLCV adjustment.
- Adjustment audit logging.

### Adjustment Rules

- Historical prices before an ex-date are adjusted.
- Prices on or after the ex-date are not adjusted for that action.
- OHLC prices are divided by the cumulative adjustment factor.
- Volume is multiplied by the cumulative adjustment factor.
- Multiple applicable corporate actions have their factors multiplied.

## Important Scripts

| Script | Purpose |
|---|---|
| `download_historical_bhavcopy.py` | Downloads historical NSE Bhavcopy archives. |
| `extract_historical_bhavcopy.py` | Extracts and validates downloaded Bhavcopy archives. |
| `process_corporate_actions.py` | Processes corporate-action records. |
| `process_historical_bhavcopy_bulk.py` | Consolidates 2021–2026 Legacy and UDiFF Bhavcopy CSVs. |
| `validate_historical_full.py` | Validates the 2021–2026 consolidated dataset and calendar. |
| `reconcile_historical_sources.py` | Reconciles 2021–2026 consolidated records against raw CSVs in SQLite. |
| `adjust_historical_prices.py` | Adjusts historical OHLCV data. |
| `test_corporate_adjustments.py` | Tests adjustment calculations and date handling. |
| `validate_data.py` | Validates processed datasets. |

## Generated Datasets

### Historical Input

- `processed/historical_prices_20240701_20240705.csv` - Original five-day historical input.
- `processed/historical_20240708.csv` - Processed July 8 UDiFF data.
- `processed/historical_prices_20240701_20240708.csv` - Combined six-day historical input.

### Adjusted Data

- `processed/adjusted_historical_prices_20240701_20240705.csv` - Five-day adjusted data.
- `processed/adjusted_historical_prices_20240701_20240708.csv` - Six-day adjusted data with raw and adjusted OHLCV values.
- `processed/prices.csv` - Original five-day final dataset.
- `processed/prices_20240701_20240708.csv` - Six-day final adjusted dataset.

### Audit Logs

- `logs/corporate_action_adjustment_log.csv` - Original five-day adjustment audit.
- `logs/corporate_action_adjustment_log_20240701_20240708.csv` - Six-day adjustment audit.
- `logs/data_quality_flags.csv` - Data-quality validation flags.

## Six-Day Processing Results

- Historical input records: 11,464.
- Unique tickers: 1,921.
- Trading dates: 6.
- Corporate actions loaded: 18.
- Adjustment audit entries: 83.
- Corporate-action unit tests: 15 passed.
- Invalid adjusted OHLCV records: 0.
- Duplicate date/ticker records: 0.
- Structural validation: All configured datasets passed.
- Six-day daily price-movement flags: 0.
- Data-quality flags: 0.

## 2021–2026 Historical Pipeline Status

- `processed/historical_2021_2026/historical_prices_2021_2026.csv` — 2,494,000 unadjusted EQ records across 1,233 trading sessions (`2021-12-27` to `2026-12-24`) and 3,399 unique tickers.
- `config/trading_calendar.csv` — 1,233 verified trading sessions.
- `logs/full_historical_validation_report.txt` — Full structural & calendar validation: PASS.
- `logs/historical_reconciliation.sqlite` & `logs/historical_reconciliation_report.txt` — Full 1,233-file source-to-output reconciliation (`2,494,000` keys, `12,470,000` field comparisons, `0` mismatches): PASS.

## Outstanding Validation

- Corporate-action source records across 2021–2026 require independent verification before generating a 5-year adjusted dataset.
- Independent second-source price verification (`processed/second_source_prices.csv`) and manual comparison of 20 randomly selected records remain pending.

**Note:** Structural validation passing does not establish independent market-data accuracy or complete historical coverage.
