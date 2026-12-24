# Week 1 – Exchange Order Book / Matching Engine

## 1. Overview

This project implements a basic Exchange Order Book and Matching Engine using C++.

The matching engine processes BUY and SELL orders, matches compatible orders, handles partial executions, supports order cancellation, and maintains the remaining orders in the order book.

## 2. Project Structure

- `book.cpp` – C++ implementation of the matching engine.
- `orders.txt` – Input file containing exchange orders.
- `expected.txt` – Expected program output.
- `actual.txt` – Actual program output.
- `DESIGN.md` – Design and implementation details.
- `worksheet.csv` – Test and validation worksheet.
- `VALIDATION.md` – Validation results.
- `tests/` – Contains individual test cases.

## 3. Order Input Format

Orders are provided through a text file.

### BUY and SELL format

TYPE ORDER_ID PRICE QUANTITY

Example:

```text
BUY 1 100 10
SELL 2 95 5
```

### CANCEL format

```text
CANCEL ORDER_ID
```

Example:

```text
CANCEL 1
```

## 4. Matching Rules

The matching engine follows these rules:

### Price Priority

- BUY orders with higher prices receive priority.
- SELL orders with lower prices receive priority.

### Time Priority (FIFO)

When multiple orders have the same price, the earliest order is matched first.

### Matching Conditions

- A BUY order matches when its price is greater than or equal to the best SELL price.
- A SELL order matches when its price is less than or equal to the best BUY price.

### Partial Execution

If an order cannot be completely filled, its remaining quantity stays in the order book.

### Cancellation

Orders can be cancelled using their unique order IDs, provided they are still present in the order book.

## 5. Data Structures Used

- `map` – Maintains price levels in priority order.
- `deque` – Maintains FIFO order within each price level.
- `struct Order` – Stores order information.

## 6. Compilation

Compile using:

```bash
g++ -std=c++17 -Wall -Wextra book.cpp -o exchange
```

## 7. Execution

On Windows PowerShell:

```powershell
.\exchange.exe
```

The program reads orders from `orders.txt`, processes matching and cancellation commands, and displays the remaining order book.

## 8. Test Cases

The following test cases are included:

1. `empty` – Tests an empty order book.
2. `no_cross` – Tests orders that cannot be matched.
3. `fifo` – Tests first-in-first-out priority.
4. `levels` – Tests multiple price levels.
5. `cancel` – Tests order cancellation.
6. `sweep` – Tests matching across multiple price levels.
7. `my_test` – Tests custom order scenarios.

## 9. Current Implementation Status

- [x] BUY order processing.
- [x] SELL order processing.
- [x] Price priority.
- [x] FIFO time priority.
- [x] Partial order matching.
- [x] Multiple price levels.
- [x] Sweep matching.
- [x] Order cancellation.
- [x] Input validation for basic order fields.

## 10. Conclusion

The Week 1 Exchange Order Book project demonstrates the fundamental concepts of an electronic exchange matching engine using C++.

It implements price-time priority, order matching, partial execution, cancellation, and order book management.

This is an educational implementation and can be extended with additional exchange features in future development.