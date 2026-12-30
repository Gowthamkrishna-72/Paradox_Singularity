# Exchange Component

Price-time priority order book and matching engine implementations.

## Language & Runtime
- **C++17 / C++14** (standard library only; no external dependencies)

## Structure
- `Week1/` — Week 1 standalone matching engine (`book.cpp`), `DESIGN.md`, `VALIDATION.md`, `README.md`, `worksheet.csv`, and 7 test scenarios (`empty`, `no_cross`, `fifo`, `levels`, `cancel`, `sweep`, `my_test`).
- `engine/` — Hardened header-only matching engine (`order_book.hpp`) and test suite (`test_exchange.cpp`, 4 suites).

## Build & Test
```powershell
g++ -std=c++17 -O2 -Wall -Wextra exchange\engine\test_exchange.cpp -o exchange\engine\test_exchange.exe
.\exchange\engine\test_exchange.exe
```

## Pending for Horizon Evaluator
- Contract 2 TCP JSON-line server (`--port {port}`, supporting ≥ 4 concurrent connections) requires the Starter Pack's `docs/contract2_v1.md`.
