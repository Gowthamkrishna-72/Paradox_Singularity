# Backtester Validation – Week 1

## 1. Functional Validation

| Test | Expected Result | Status |
|---|---|---|
| Compile the program | Successful compilation | PASS |
| Execute the program | Successful execution | PASS |
| Verify daily portfolio equity | Matches expected calculations | PASS |
| Verify transaction fees | 0.1% fee calculated correctly | PASS |
| Verify final profit | 38.94 | PASS |
| Verify percentage return | 3.894% | PASS |

## 2. Input Validation Tests

The following tests are planned and must be executed before marking them as passed.

| Test | Expected Behaviour | Status |
|---|---|---|
| Missing CSV file | Display file-opening error | NOT TESTED |
| Invalid opening price | Display invalid-price error | NOT TESTED |
| Negative closing price | Display invalid-stock-price error | NOT TESTED |
| Missing trading-day row | Display expected-five-days error | NOT TESTED |
| Duplicate trading date | Display duplicate-date error | NOT TESTED |

## 3. Conclusion

The basic backtesting implementation compiled and executed successfully. Its output matched the expected portfolio calculations for the supplied sample dataset.

Additional input-validation tests are pending.