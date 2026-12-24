# Exchange Week 1 – Validation Report

## 1. Objective

The objective of validation is to verify that the Exchange Week 1 order book and matching engine correctly process BUY and SELL orders, execute trades according to price-time priority, support order cancellation, and maintain the correct remaining order book.

## 2. Validation Environment

- **Language:** C++
- **Standard:** C++17
- **Compiler:** g++
- **Module:** Exchange – Week 1
- **Validation Type:** Functional Testing

## 3. Test Cases and Results

| Test ID | Test Name | Validation Objective | Status |
|---|---|---|---|
| TC01 | Empty | Verify behaviour with no orders | PASSED |
| TC02 | No Cross | Verify unmatched orders remain in the book | PASSED |
| TC03 | FIFO | Verify FIFO priority for orders at the same price | PASSED |
| TC04 | Price Levels | Verify price priority across multiple price levels | PASSED |
| TC05 | Cancellation | Verify cancellation of an existing order | PASSED |
| TC06 | Sweep | Verify matching across multiple price levels | PASSED |
| TC07 | Custom | Verify successful and unsuccessful cancellation scenarios | PASSED |

## 4. Validation Details

### TC01 – Empty Order Book
- Tested with an empty input file.
- Verified that the program displays empty BUY and SELL order books.
- Result: PASSED.

### TC02 – No Crossing Orders
- Tested with BUY and SELL orders that do not satisfy matching conditions.
- Verified that all orders remain unmatched in the order book.
- Result: PASSED.

### TC03 – FIFO Matching
- Submitted multiple BUY orders at the same price.
- Submitted a SELL order that matched both BUY orders.
- Verified that the earlier BUY order was matched first.
- Result: PASSED.

### TC04 – Price Priority
- Submitted BUY orders at different price levels.
- Introduced a SELL order that crossed multiple BUY price levels.
- Verified that the highest-priced BUY order was matched first.
- Result: PASSED.

### TC05 – Order Cancellation
- Submitted multiple orders.
- Cancelled an existing order using its order ID.
- Verified that the specified order was removed while other orders remained unaffected.
- Result: PASSED.

### TC06 – Sweep Matching
- Submitted multiple SELL orders at different price levels.
- Introduced a BUY order with sufficient price and quantity to match across multiple levels.
- Verified that matching occurred in the correct price priority.
- Result: PASSED.

### TC07 – Custom Cancellation Test
- Submitted BUY and SELL orders.
- Attempted to cancel an existing order.
- Attempted to cancel a non-existing order.
- Verified successful cancellation and appropriate failure handling.
- Result: PASSED.

## 5. Matching Engine Validation

The following behaviours were verified:

- BUY orders are matched against the lowest available SELL price.
- SELL orders are matched against the highest available BUY price.
- Matching occurs only when BUY price is greater than or equal to SELL price.
- FIFO priority is maintained for orders at the same price level.
- Partial order execution is supported.
- Remaining quantities are maintained correctly.
- Orders can be cancelled using their order IDs.
- The order book displays remaining BUY and SELL orders correctly.

## 6. Data Structure Validation

The implementation uses:

- `std::map` to maintain price-level ordering.
- `std::deque` to maintain FIFO order within each price level.

These structures support price-time priority matching and efficient access to the best available price levels.

## 7. Final Validation Summary

| Metric | Result |
|---|---|
| Total Test Cases | 7 |
| Passed | 7 |
| Failed | 0 |
| Pending | 0 |
| Overall Status | PASSED |

## 8. Conclusion

The Exchange Week 1 order book and matching engine successfully passed all seven defined test cases.

The implementation demonstrates correct price-time priority matching, FIFO execution, partial fills, order cancellation, and order book maintenance for the tested scenarios.

**Final Status: WEEK 1 VALIDATION COMPLETED.**