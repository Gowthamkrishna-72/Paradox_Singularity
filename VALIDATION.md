# VALIDATION LOG

## Repository Setup

- [x] Shared repository created
- [x] All three members added
- [x] Git identities configured
- [x] Folder structure created
- [x] `.gitignore` added
- [x] Branch protection configured
- [x] CODEOWNERS configured
- [x] Pull Request template created

## Member Contributions

| Member | Contribution | PR Link | Validator | Status |
|---|---|---|---|---|
| Member 1 | Team information | Pending | Member 2 | Pending |
| Member 2 | Team information | Pending | Member 3 | Pending |
| Member 3 | Team information | Pending | Member 1 | Pending |

## Data Component Validation

### Historical Data Processing

- [x] Legacy NSE Bhavcopy processing
- [x] UDiFF Bhavcopy processing
- [x] Historical batch processing
- [x] Historical universe exception recorded
- [x] Final dataset generation

### Corporate Actions

- [x] Bonus factor calculation
- [x] Stock split factor calculation
- [x] Cumulative adjustment factors
- [x] Historical OHLCV adjustment
- [x] Ex-date boundary handling
- [x] Multiple corporate actions on the same date
- [x] Corporate-action audit log generated

### Automated Tests

- [x] Corporate-action unit tests: 15 passed
- [x] Historical dataset validation
- [x] Final `prices.csv` validation

### Latest Validation Results

| Dataset | Records | Errors | Status |
|---|---:|---:|---|
| `legacy_test_20240705.csv` | 1,906 | 0 | PASS |
| `udiff_test_20261224.csv` | 2,814 | 0 | PASS |
| `historical_prices_20240701_20240705.csv` | 9,555 | 0 | PASS |
| `prices_20240701_20240708.csv` | 11,464 | 0 | PASS |

### Corporate Action Processing Results

| Metric | Result |
|---|---:|
| Corporate actions loaded | 18 |
| Six-day historical records processed | 11,464 |
| Six-day adjustment audit entries | 83 |
| Corporate-action unit tests passed | 15 |
| Invalid adjusted OHLCV records | 0 |
| Duplicate date/ticker records | 0 |

### Manual Corporate-Action Verification

**Verification Date:** 2026-12-26

**Historical Verification Dataset:** `data/processed/prices.csv` (five-day dataset)

#### Verified Securities

| Ticker | Corporate Action | Ex-Date | Adjustment Factor | Result |
|---|---|---|---:|---|
| OIL | Bonus 1:2 | 2024-07-02 | 1.5 | PASS |
| REMSONSIND | Face-value split Rs 10 to Rs 2 | 2024-07-05 | 5.0 | PASS |

#### Verified Adjusted Closing Prices

| Date | OIL | REMSONSIND |
|---|---:|---:|
| 2024-07-01 | 475.90 | 203.50 |
| 2024-07-02 | 485.35 | 208.06 |
| 2024-07-03 | 495.30 | 204.65 |
| 2024-07-04 | 492.35 | 214.60 |
| 2024-07-05 | 489.50 | 207.55 |

#### Verification Outcome

- [x] OIL historical prices adjusted before the bonus ex-date.
- [x] REMSONSIND historical prices adjusted before the split ex-date.
- [x] Ex-date prices remain unadjusted.
- [x] Subsequent prices remain unadjusted.
- [x] Five-day final dataset contains the expected adjusted closing prices.

**Manual Verification Result: PASS**

This manual verification covers two selected corporate-action cases in the five-day dataset only. It does not establish complete corporate-action coverage across the dataset.

## Data Quality and Limitations

### Completed Checks

- [x] Structural validation completed for all four configured datasets.
- [x] Duplicate date/ticker checks completed.
- [x] Adjusted OHLCV validation completed.
- [x] Daily price-movement check executed on the six-day final dataset.
- [x] Data-quality flag log generated.
- [x] Corporate-action unit tests completed: 15 passed.

### Latest Validation Findings

- All four configured datasets passed structural validation.
- Structural validation errors: 0.
- Duplicate date/ticker records in the six-day final dataset: 0.
- Invalid adjusted OHLCV records: 0.
- Daily price-movement flags in the six-day final dataset: 0.
- Data-quality flags recorded: 0.

The trading calendar (`data/config/trading_calendar.csv`) was integrated on 2026-12-27 with 1,233 trading sessions (`2021-12-27` to `2026-12-24`). Re-running `validate_data.py` with the calendar loaded passed all structural checks and recorded 82 `missing_trading_day` quality flags across the 5-day (20) and 6-day (62) datasets.

Independent second-source comparison was not performed because `data/processed/second_source_prices.csv` was unavailable. Manual comparison of 20 randomly selected records remains pending.

Zero movement flags and successful structural checks do not independently certify market-data accuracy.

## 2021–2026 Historical Pipeline Validation (Updated 2026-12-27)

### Completed Checks

- [x] Historical archive download (`data/scripts/download_historical_bhavcopy.py`): 1,233 ZIP archives (`624` skipped, `609` downloaded, `72` HTTP 404 holidays, `0` failed).
- [x] Archive extraction (`data/scripts/extract_historical_bhavcopy.py`): 1,233 CSV files extracted (`0` failed/conflicts).
- [x] Bulk consolidation (`data/scripts/process_historical_bhavcopy_bulk.py`): 1,233 files (`623` Legacy, `610` UDiFF) consolidated into `data/processed/historical_2021_2026/historical_prices_2021_2026.csv`.
- [x] Full structural & calendar validation (`data/scripts/validate_historical_full.py`): 2,494,000 records, 1,233/1,233 calendar sessions, 0 errors (`data/logs/full_historical_validation_report.txt`).
- [x] Full SQLite source-to-output reconciliation (`data/scripts/reconcile_historical_sources.py`): 2,494,000 records and 12,470,000 field comparisons matched with 0 mismatches, 0 missing records, and 0 orphan records (`data/logs/historical_reconciliation_report.txt`).
- [x] Independent sample audits (`data/logs/independent_source_audit_200.csv`, `data/logs/independent_source_audit_1000.csv`): 200/200 PASS and 1,000/1,000 PASS.

### 2021–2026 Pipeline Metrics

| Metric | Result |
|---|---:|
| Source archives & extracted CSVs | 1,233 |
| Legacy / UDiFF files | 623 / 610 |
| Consolidated EQ records | 2,494,000 |
| Filtered non-EQ / non-CM records | 964,185 |
| Distinct trading dates | 1,233 (`2021-12-27` to `2026-12-24`) |
| Distinct tickers | 3,399 |
| Duplicate `(date, ticker)` keys | 0 |
| SQLite `output_records` (`source_seen=1`) | 2,494,000 |
| SQLite `source_keys` | 2,494,000 |
| Field comparisons (`open`, `high`, `low`, `close`, `volume`) | 12,470,000 |
| Field mismatches / missing / orphans | 0 |

## Outstanding Work

- [x] Independently verify all 18 recorded corporate-action source records (2026-12-27: all 18 marked `SOURCE_VERIFIED` via public NSE/BSE/issuer sources and ex-date price-ratio cross-check; full 3,399-ticker expansion remains optional follow-up work).
- [ ] Complete second-source comparison (`data/processed/second_source_prices.csv`) and manual comparison of 20 random records.
- [ ] Complete and document remaining data-quality checks (e.g. daily movement flags across 2021–2026).
- [x] Integrate and verify the exchange trading calendar (`data/config/trading_calendar.csv`).
- [ ] Obtain independent team validation and approvals.
- [ ] Complete remaining team Pull Requests and reviews (and restore/verify `.git` repository metadata if needed).
- [ ] Confirm another team can rebuild the dataset using the README.

## Validation Notes

Record the checks performed, their results, reviewer and approval for each contribution.

**Important:** Passing automated validation confirms the implemented structural and numerical checks. It does not independently certify the accuracy or completeness of source market data.

**Current Data Validation Status:** Six-day structural validation, selected five-day corporate-action manual verification, full 2021–2026 historical consolidation (both `historical_prices_2021_2026.csv` and rebuilt `historical_ohlcv.csv` via Legacy + UDiFF `build_unified_historical_ohlcv.py`), calendar validation, and SQLite source-to-output reconciliation passed. Full 5-year corporate-action source verification/adjustment, independent second-source comparison, Horizon Contract 1/2 CLI integration, Docker build validation, and team approvals remain pending.

## 2026-12-30 Engineering Audit & Fixes

- **Unified OHLCV Builder (`data/scripts/build_unified_historical_ohlcv.py`)**: Upgraded to parse both Legacy (`629` files) and UDiFF (`611` files) raw CSVs with numeric/date validation, duplicate-conflict detection, and atomic write. Rebuilt `data/processed/historical_ohlcv.csv` (previous copy backed up to `data/processed/historical_ohlcv.csv.bak`): `2,494,000` EQ records, `1,233` trading dates (`2021-12-27` to `2026-12-24`), `3,399` tickers, `0` skipped files, `0` malformed rows, `14,275` identical duplicates deduplicated, `0` conflicting duplicates.
- **Records by Year**: `2021`: 8,305 | `2022`: 438,894 | `2023`: 445,186 | `2024`: 461,929 | `2025`: 529,758 | `2026`: 609,928.
- **Python vs. C++ Backtester Parity**: Confirmed identical SMA 5/20 prior-bar logic, `open` execution, `0.001` fee rate, and `close` equity marking. Difference on 623-bar `RELIANCE` (`79,936.79` vs `97,033.2673`) is fully explained by Python's default `RiskLimits(max_position_fraction=0.95, max_drawdown_pct=20.0)`. With matching limits (`1.0`, `1e9`), Python produced `97,033.2672` (`41` fills).
- **Regression Tests**: Added `tests/test_unified_ohlcv_and_parity.py` covering Legacy+UDiFF merging, malformed/skipped reporting, duplicate conflicts, signal causality (no look-ahead), and risk-limit parity.
- **Validator Sign-off**: Pending human reviewer approval (PR #2: `week1` -> `main`).
