# Exchange Week 1 - Design Document

## 1. Architecture

The matching engine is implemented in C++17.

Its main responsibilities are:
- Reading order commands from orders.txt.
- Maintaining resting buy and sell orders.
- Matching incoming orders against compatible resting orders.
- Handling cancellation requests.
- Reporting fills, resting orders, expiration and rejection.

## 2. Order Structure

Each order contains:
- Unique order ID.
- Side: Buy or Sell.
- Price.
- Remaining quantity.
- Order type: Limit or Market.

## 3. Data Structures

The implementation uses:
- std::list<Order> to maintain resting orders in arrival order.
- std::set<std::string> to track every order ID previously used.

The list preserves arrival order and supports removal of filled or cancelled orders.

The set prevents reuse of previously submitted order IDs.

## 4. Price-Time Priority

For incoming buy orders:
- Select the lowest-priced compatible resting sell order.
- A limit buy can match only when the resting sell price is at or below its limit.

For incoming sell orders:
- Select the highest-priced compatible resting buy order.
- A limit sell can match only when the resting buy price is at or above its limit.

When multiple compatible orders have the same price, the earliest resting order is selected.

The implementation scans the resting orders and selects the best price while preserving FIFO priority for equal prices.

## 5. Trade Execution

- Trade quantity is the smaller of incoming and resting quantities.
- Trade price is the resting order's price.
- Both order quantities are reduced by the executed quantity.
- Completely filled resting orders are removed.
- Partially filled resting orders retain their original queue position.

## 6. Market Orders

Market orders do not specify an execution price.

They match against the best available opposite-side orders.

Any unfilled market-order quantity expires and is never added to the resting book.

## 7. Cancellation

Cancellation uses the X command followed by an order ID.

A cancellation removes the remaining quantity of an active resting order.

Cancellation is rejected when the ID is unknown or the order has already been filled or cancelled.

Previously used IDs cannot be reused.

## 8. Input and Output

Input commands:

- L id side price quantity
- M id side 0 quantity
- X id

Output records:

- REST id price quantity
- FILL incoming_id resting_id price quantity
- CANCEL id quantity
- EXPIRE id quantity
- REJECT id
- OPEN id side price quantity

OPEN records list all remaining resting orders in arrival order.

## 9. Complexity

Let N be the number of resting orders.

- Best compatible order search: O(N).
- Insertion into the resting-order list: O(1), excluding matching.
- Removal of a known list iterator: O(1).
- ID lookup in the used-ID set: O(log N).
- Cancellation search: O(N).

Matching complexity depends on the number of resting orders examined and executed.

## 10. Current Limitations

- The implementation is intended for the Week 1 text-based exercise.
- It is not a network exchange protocol.
- It does not implement persistence or recovery.
- It does not implement concurrent order submission.
- It does not implement a production exchange's risk controls.
