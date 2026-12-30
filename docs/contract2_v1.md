# Contract 2 — Exchange & Market-Making Bot Protocol (Provisional Local Spec)

> [!IMPORTANT]
> **Status:** The official Starter Pack `docs/contract2_v1.md` was not included in the repository or handover PDFs. This file documents the **provisional JSON-line protocol** implemented by `exchange/main.py` and `bots/main.py`, derived from **Genesis 2.0 Week 1 – Guide 02** (p. 11) and the **Singularity Submission Guide** (pp. 5, 10).
> Reconcile field names and edge cases against the official Starter Pack `docs/contract2_v1.md` before final evaluator scoring.

## Transport
- TCP socket, newline-delimited JSON (**NDJSON**, UTF-8, one JSON object per line).
- Exchange (`exchange/main.py`) accepts `--port <int>` and binds `0.0.0.0:<port>`.
- Supports at least 4 concurrent client connections (thread-per-client with a lock-protected matching engine).
- Bot (`bots/main.py`) accepts `--host <str> --port <int>` and trades until the connection closes.

## Client -> Exchange Messages

### `new_order`
```json
{"type": "new_order", "order_id": "ord-1", "symbol": "SIM", "side": "BUY", "order_type": "LIMIT", "price": 100.0, "qty": 10}
```
- `side`: `"BUY"` / `"SELL"` (also accepts `"B"` / `"S"`, case-insensitive).
- `order_type`: `"LIMIT"` / `"MARKET"` (defaults to `"LIMIT"`).
- `price`: positive number for `LIMIT`; ignored/`0` for `MARKET`.
- `qty`: positive integer.
- `order_id`: unique string across the session; reuse is rejected.

### `cancel`
```json
{"type": "cancel", "order_id": "ord-1"}
```
- Only cancels the remaining open quantity owned by the requesting client connection.

## Exchange -> Client Messages

### `ack`
```json
{"type": "ack", "order_id": "ord-1", "status": "ACCEPTED", "remaining_qty": 10, "action": "NEW"}
```

### `reject`
```json
{"type": "reject", "order_id": "ord-1", "reason": "Duplicate order_id"}
```

### `fill`
Sent to both the incoming (aggressor) client and the resting (maker) client:
```json
{"type": "fill", "incoming_id": "ord-2", "resting_id": "ord-1", "symbol": "SIM", "price": 100.0, "qty": 5, "side": "BUY", "liquidity": "TAKER"}
```

### `book_update`
Broadcast to connected clients when top-of-book changes:
```json
{"type": "book_update", "symbol": "SIM", "best_bid": 99.0, "best_bid_qty": 10, "best_ask": 101.0, "best_ask_qty": 10, "last_price": 100.0}
```

## Matching Rules
- Price-time priority (FIFO at equal price).
- Execution occurs at the **resting** order's price.
- Partial fills preserve the resting order's queue position.
- Unfilled `MARKET` quantity expires immediately (never rests).
- Hard validation rejects malformed JSON, unknown message types, duplicate `order_id`, non-positive `qty`, and invalid `LIMIT` prices.

## Market-Making Bot Rules
- Hard inventory limit: `|position| <= 100` units at all times.
- Quotes symmetric bid/ask around the mid-price (or last/default reference price) with linear inventory skew.
- Tracks fills and updates position immediately on every `fill` event.
