# Week 1 - Exchange Order Book / Matching Engine

## 1. Overview

This project implements a basic exchange order book and matching engine using C++17.

It supports limit orders, market orders, price-time priority, partial fills, cancellations, market-order expiration and rejection of invalid requests.

## 2. Project Structure

- book.cpp - Matching-engine implementation.
- book.exe - Compiled Windows executable.
- orders.txt - Main input scenario.
- expected.txt - Official expected output.
- actual.txt - Captured program output.
- DESIGN.md - Architecture and matching rules.
- worksheet.csv - Ten-order walkthrough.
- VALIDATION.md - Test results.
- tests/ - Seven independent test scenarios.

## 3. Input Format

### Limit order

L id side price quantity

Examples:

L A S 102 4
L D B 99 6

B represents Buy and S represents Sell.

### Market order

M id side 0 quantity

Example:

M F B 0 6

The price field is a placeholder and is not used as an execution price.

### Cancellation

X id

Example:

X C

## 4. Matching Rules

### Price priority

- Buy orders match the lowest available compatible sell price.
- Sell orders match the highest available compatible buy price.

### Time priority

Orders at the same price are matched in arrival order.

### Execution price

The trade executes at the resting order's price.

### Partial fills

The smaller of incoming and resting quantities is executed.

A partially filled resting order retains its original queue position.

### Market orders

Any unfilled market-order quantity expires. It never rests in the book.

### Cancellation

Only the remaining quantity of an active order can be cancelled.

Unknown, filled or previously cancelled IDs are rejected. Previously used IDs cannot be reused.

## 5. Compilation

From the Week1 directory:

g++ -std=c++17 -O2 -Wall -Wextra book.cpp -o book.exe

## 6. Execution

Run from the directory containing orders.txt:

.\book.exe

The executable reads orders.txt from its current working directory.

## 7. Automated Tests

Seven independent test scenarios are included:

1. empty - Market order against an empty book.
2. no_cross - Non-crossing limit orders.
3. fifo - FIFO priority at the same price.
4. levels - Matching across price levels.
5. cancel - Cancellation, duplicate cancellation and ID reuse.
6. sweep - Market order matching across multiple levels.
7. my_test - Market sell against an empty bid side.

Each test directory contains orders.txt, expected.txt and actual.txt.

## 8. Implementation Status

- [x] Limit orders
- [x] Market orders
- [x] Price priority
- [x] FIFO time priority
- [x] Partial execution
- [x] Multiple price levels
- [x] Market-order expiration
- [x] Cancellation
- [x] Rejection of invalid requests
- [x] Global order-ID uniqueness
- [x] Seven functional test scenarios

## 9. Scope

This is an educational Week 1 matching-engine implementation. It is not a production exchange or the Week 2 network protocol.
