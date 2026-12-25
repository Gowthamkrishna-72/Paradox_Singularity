
# Data Component

Purpose:
This component will handle stock market data collection,
cleaning, processing and validation.

Language: Python

Implementation: To be decided.


## Historical Data Notes

- Historical NSE Bhavcopy data uses the legacy format before 8 July 2024.
- NSE introduced the UDiFF Bhavcopy format from 8 July 2024.
- Both formats are supported by `scripts/process_bhavcopy_formats.py`.
- The historical universe check identified one exception: TMPV.
- TMPV is a post-demerger security. Historical TATAMOTORS records
  are preserved separately and are not automatically mapped to TMPV.
- Historical universe exceptions are recorded in
  `data/processed/historical_universe_exceptions.csv`.