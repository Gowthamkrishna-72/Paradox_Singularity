# Exchange Order Book – Design Document

## 1. Architecture

The system consists of three main components:

1. Order – Stores individual order information.
2. OrderBook – Maintains buy and sell orders and performs matching.
3. Main – Reads input commands and passes them to the OrderBook.

## 2. Order Structure

Each order contains:

- Order ID
- Order Type (BUY or SELL)
- Price
- Quantity

## 3. Data Structures

### Buy Order Book

Uses:

`map<int, deque<Order>, greater<int>>`

Higher-priced buy orders are prioritized.

### Sell Order Book

Uses:

`map<int, deque<Order>>`

Lower-priced sell orders are prioritized.

### FIFO Management

Each price level uses a deque to preserve arrival order.

## 4. Matching Algorithm

When a BUY order arrives:

1. Check the lowest SELL price.
2. Verify that the BUY price is sufficient.
3. Execute a trade.
4. Update both quantities.
5. Remove completely filled orders.
6. Continue until no compatible SELL order remains or the BUY order is filled.
7. Store any remaining BUY quantity.

When a SELL order arrives, the reverse process is followed using the highest BUY price.

## 5. Cancellation Algorithm

1. Search the BUY order book.
2. If the ID is found, remove the order.
3. Otherwise, search the SELL order book.
4. If found, remove the order.
5. If neither contains the ID, display a cancellation failure message.

## 6. Complexity

Let N represent the number of price levels and M the number of orders at a price level.

- Price-level lookup: O(log N)
- Adding an order: O(log N), excluding matching.
- Cancellation: O(N + M) in the worst case.
- Matching: Depends on the number of orders executed.

## 7. Design Decisions

- Ordered maps are used for price priority.
- Deques are used for FIFO ordering.
- Partial matching is supported.
- Empty price levels are removed automatically.
- Incoming orders are matched against the best available opposite-side price.