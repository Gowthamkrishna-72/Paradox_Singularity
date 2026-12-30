# Exchange Week 1 - Validation Report

## 1. Objective

Verify that the matching engine processes limit and market orders according to price-time priority, supports partial fills and cancellations, and maintains the correct remaining order book.

## 2. Validation Environment

- Language: C++
- Standard: C++17
- Compiler: g++
- Module: Exchange Week 1
- Platform: Windows
- Validation type: Functional testing

## 3. Main Official Example

The main input scenario in orders.txt was executed.

The observed output matched the official expected output from the Week 1 Guide 02 example.

Expected and observed output:

REST A 102 4
REST B 101 3
REST C 101 5
REST D 99 6
FILL E B 101 3
FILL E C 101 3
CANCEL C 2
FILL F A 102 4
EXPIRE F 2
REST G 99 2
FILL H D 99 6
FILL H G 99 1
REJECT D
OPEN G B 99 1

Main example: PASS.

## 4. Functional Test Results

All seven test folders were executed using the compiled book.exe.

| Test | Scenario | Result |
|---|---|---|
| TC01 | Empty | PASS |
| TC02 | No crossing | PASS |
| TC03 | FIFO | PASS |
| TC04 | Price levels | PASS |
| TC05 | Cancellation | PASS |
| TC06 | Market sweep | PASS |
| TC07 | Custom market sell | PASS |

## 5. Behaviour Verified

- Limit orders rest when they cannot be fully matched.
- Market orders match available opposite-side liquidity.
- Unfilled market-order quantities expire.
- Better prices receive priority.
- Equal-price orders follow FIFO.
- Partial fills update remaining quantities.
- Trade prices use the resting order's price.
- Cancellation removes remaining quantity.
- Invalid cancellation requests are rejected.
- Previously used order IDs cannot be reused.
- OPEN records report remaining orders in arrival order.

## 6. Test Summary

| Metric | Result |
|---|---:|
| Test scenarios | 7 |
| Passed | 7 |
| Failed | 0 |
| Pending | 0 |

Functional test result: PASS.

## 7. Limitations

This validation covers the seven supplied functional scenarios and the official main example.

It does not establish production readiness, concurrency safety, persistence, network-protocol compliance or performance under exchange-scale workloads.

## 8. Validator Sign-off

Validator name: ______________________

Date: _______________________________

Signature: ___________________________
