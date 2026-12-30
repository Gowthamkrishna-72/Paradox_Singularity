"""Horizon Contract 2 TCP JSON-line matching engine server.

Implements a multi-client, price-time priority (FIFO) exchange matching engine
speaking NDJSON over TCP, matching Genesis 2.0 Guide 02 and the evaluator
behaviors surfaced in ME-01..ME-31:
- Order ack -> fill(s) -> book_update ordering
- Exact cancel rejection reasons: unknown_order, already_filled, already_cancelled, not_owner
- Validation rejection reasons: bad_qty, off_tick, bad_price, duplicate_id, bad_line
- Market order remainder cancels with reason market_unfilled
- Partial fills preserve resting time priority
- book_update includes top 5 bids and top 5 asks summed per price level
- Supports reset command (clears book, ids, last_trade; preserves tick if omitted)
- Closed connection's resting orders stay in the book and continue to match
- Malformed lines return an error + book_update without crashing the server
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
import signal
import socket
import threading
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from typing import Dict, List, Optional, Tuple


@dataclass
class RestingOrder:
    order_id: str
    symbol: str
    side: str  # "B" or "S"
    price: float
    qty: int
    seq: int
    owner: str


class MatchingEngine:
    """Thread-safe FIFO price-time priority matching engine."""

    def __init__(self, default_tick: float = 0.01) -> None:
        self._lock = threading.Lock()
        self._seq = itertools.count(1)
        self._tick: float = default_tick
        self._seen_ids: set[str] = set()
        self._order_status: Dict[str, str] = {}  # order_id -> OPEN | FILLED | CANCELLED
        self._order_owner: Dict[str, str] = {}
        self._books: Dict[str, List[RestingOrder]] = {}
        self._last_price: Dict[str, Optional[float]] = {}

    def _normalize_side(self, raw: object) -> Optional[str]:
        if not isinstance(raw, str):
            return None
        val = raw.strip().upper()
        if val in ("B", "BUY"):
            return "B"
        if val in ("S", "SELL"):
            return "S"
        return None

    def _is_on_tick(self, price: float) -> bool:
        if self._tick <= 0.0:
            return True
        dp = Decimal(str(price))
        dt = Decimal(str(self._tick))
        rem = dp % dt
        return rem == Decimal(0)

    def _top_levels(self, orders: List[RestingOrder], side: str, limit: int = 5) -> List[List[float]]:
        agg: Dict[float, int] = defaultdict(int)
        for o in orders:
            if o.side == side:
                agg[o.price] += o.qty
        sorted_prices = sorted(agg.keys(), reverse=(side == "B"))[:limit]
        return [[px, agg[px]] for px in sorted_prices]

    def book_update(self, symbol: str = "SIM") -> dict:
        orders = self._books.get(symbol, [])
        bids = self._top_levels(orders, "B", limit=5)
        asks = self._top_levels(orders, "S", limit=5)
        return {
            "type": "book_update",
            "symbol": symbol,
            "bids": bids,
            "asks": asks,
            "best_bid": bids[0][0] if bids else None,
            "best_bid_qty": bids[0][1] if bids else 0,
            "best_ask": asks[0][0] if asks else None,
            "best_ask_qty": asks[0][1] if asks else 0,
            "last_price": self._last_price.get(symbol),
            "tick": self._tick,
        }

    def handle_message(self, owner: str, msg: dict) -> Tuple[List[Tuple[Optional[str], dict]], List[dict]]:
        """Process one JSON message.

        Returns (direct_events, broadcast_events), where direct_events contains
        (target_owner_or_None_for_requester, payload).
        """
        mtype = msg.get("type")
        if mtype == "new_order":
            return self._handle_new_order(owner, msg)
        if mtype == "cancel":
            return self._handle_cancel(owner, msg)
        if mtype == "reset":
            return self._handle_reset(owner, msg)
        if mtype == "ping":
            return [(None, {"type": "pong"})], []
        if mtype == "snapshot":
            symbol = str(msg.get("symbol", "SIM"))
            with self._lock:
                return [(None, self.book_update(symbol))], []
        symbol = str(msg.get("symbol", "SIM"))
        with self._lock:
            upd = self.book_update(symbol)
        return [(None, {"type": "error", "order_id": msg.get("order_id"), "reason": "unknown_type"})], [upd]

    def _handle_reset(self, owner: str, msg: dict) -> Tuple[List[Tuple[Optional[str], dict]], List[dict]]:
        with self._lock:
            raw_tick = msg.get("tick")
            if isinstance(raw_tick, (int, float)) and not isinstance(raw_tick, bool) and raw_tick > 0:
                self._tick = float(raw_tick)
            self._seen_ids.clear()
            self._order_status.clear()
            self._order_owner.clear()
            self._books.clear()
            self._last_price.clear()
            self._seq = itertools.count(1)
            symbol = str(msg.get("symbol", "SIM"))
            upd = self.book_update(symbol)
        return [(None, {"type": "ack", "action": "RESET", "status": "RESET", "tick": self._tick})], [upd]

    def _handle_new_order(self, owner: str, msg: dict) -> Tuple[List[Tuple[Optional[str], dict]], List[dict]]:
        order_id = msg.get("order_id")
        if not isinstance(order_id, str) or not order_id.strip():
            return [(None, {"type": "reject", "order_id": order_id, "reason": "bad_order_id"})], []
        order_id = order_id.strip()

        symbol = msg.get("symbol", "SIM")
        if not isinstance(symbol, str) or not symbol.strip():
            return [(None, {"type": "reject", "order_id": order_id, "reason": "bad_symbol"})], []
        symbol = symbol.strip()

        side = self._normalize_side(msg.get("side"))
        if side is None:
            return [(None, {"type": "reject", "order_id": order_id, "reason": "bad_side"})], []

        order_type = str(msg.get("order_type", "LIMIT")).strip().upper()
        if order_type not in ("LIMIT", "MARKET"):
            return [(None, {"type": "reject", "order_id": order_id, "reason": "bad_order_type"})], []

        raw_qty = msg.get("qty")
        if isinstance(raw_qty, bool) or not isinstance(raw_qty, (int, float)) or int(raw_qty) != raw_qty or int(raw_qty) <= 0:
            return [(None, {"type": "reject", "order_id": order_id, "reason": "bad_qty"})], []
        remaining = int(raw_qty)

        price = 0.0
        if order_type == "LIMIT":
            raw_price = msg.get("price")
            if isinstance(raw_price, bool) or not isinstance(raw_price, (int, float)):
                return [(None, {"type": "reject", "order_id": order_id, "reason": "bad_price"})], []
            price = float(raw_price)
            if not math.isfinite(price) or price <= 0.0:
                return [(None, {"type": "reject", "order_id": order_id, "reason": "bad_price"})], []
            if not self._is_on_tick(price):
                return [(None, {"type": "reject", "order_id": order_id, "reason": "off_tick"})], []

        msg_owner = msg.get("client_id")
        eff_owner = msg_owner.strip() if isinstance(msg_owner, str) and msg_owner.strip() else owner

        direct: List[Tuple[Optional[str], dict]] = []
        with self._lock:
            if order_id in self._seen_ids:
                return [(None, {"type": "reject", "order_id": order_id, "reason": "duplicate_id"})], []
            self._seen_ids.add(order_id)
            self._order_owner[order_id] = eff_owner

            book = self._books.setdefault(symbol, [])
            direct.append((
                None,
                {
                    "type": "ack",
                    "order_id": order_id,
                    "symbol": symbol,
                    "action": "NEW",
                    "status": "ACCEPTED",
                    "remaining_qty": remaining,
                },
            ))

            while remaining > 0:
                opp_side = "S" if side == "B" else "B"
                candidates = [o for o in book if o.side == opp_side]
                if not candidates:
                    break

                if side == "B":
                    best = min(candidates, key=lambda o: (o.price, o.seq))
                    if order_type == "LIMIT" and best.price > price:
                        break
                else:
                    best = max(candidates, key=lambda o: (o.price, -o.seq))
                    if order_type == "LIMIT" and best.price < price:
                        break

                fill_qty = min(remaining, best.qty)
                fill_px = best.price
                remaining -= fill_qty
                best.qty -= fill_qty
                self._last_price[symbol] = fill_px

                direct.append((
                    None,
                    {
                        "type": "fill",
                        "incoming_id": order_id,
                        "resting_id": best.order_id,
                        "symbol": symbol,
                        "side": "BUY" if side == "B" else "SELL",
                        "price": fill_px,
                        "qty": fill_qty,
                        "liquidity": "TAKER",
                    },
                ))
                direct.append((
                    best.owner,
                    {
                        "type": "fill",
                        "incoming_id": order_id,
                        "resting_id": best.order_id,
                        "symbol": symbol,
                        "side": "BUY" if best.side == "B" else "SELL",
                        "price": fill_px,
                        "qty": fill_qty,
                        "liquidity": "MAKER",
                    },
                ))

                if best.qty == 0:
                    self._order_status[best.order_id] = "FILLED"
                    book.remove(best)

            if remaining > 0 and order_type == "LIMIT":
                self._order_status[order_id] = "OPEN"
                book.append(
                    RestingOrder(
                        order_id=order_id,
                        symbol=symbol,
                        side=side,
                        price=price,
                        qty=remaining,
                        seq=next(self._seq),
                        owner=eff_owner,
                    )
                )
            elif remaining > 0 and order_type == "MARKET":
                self._order_status[order_id] = "CANCELLED"
                direct.append((
                    None,
                    {
                        "type": "cancel",
                        "order_id": order_id,
                        "symbol": symbol,
                        "cancelled_qty": remaining,
                        "reason": "market_unfilled",
                    },
                ))
            else:
                self._order_status[order_id] = "FILLED"

            update = self.book_update(symbol)

        return direct, [update]

    def _handle_cancel(self, owner: str, msg: dict) -> Tuple[List[Tuple[Optional[str], dict]], List[dict]]:
        order_id = msg.get("order_id")
        if not isinstance(order_id, str) or not order_id.strip():
            return [(None, {"type": "reject", "order_id": order_id, "reason": "bad_order_id"})], []
        order_id = order_id.strip()

        msg_owner = msg.get("client_id")
        eff_owner = msg_owner.strip() if isinstance(msg_owner, str) and msg_owner.strip() else owner

        with self._lock:
            status = self._order_status.get(order_id)
            if status is None:
                return [(None, {"type": "reject", "order_id": order_id, "reason": "unknown_order"})], []
            if status == "FILLED":
                return [(None, {"type": "reject", "order_id": order_id, "reason": "already_filled"})], []
            if status == "CANCELLED":
                return [(None, {"type": "reject", "order_id": order_id, "reason": "already_cancelled"})], []

            for symbol, book in self._books.items():
                for idx, order in enumerate(book):
                    if order.order_id == order_id:
                        if order.owner != eff_owner:
                            return [(None, {"type": "reject", "order_id": order_id, "reason": "not_owner"})], []
                        cancelled_qty = order.qty
                        del book[idx]
                        self._order_status[order_id] = "CANCELLED"
                        update = self.book_update(symbol)
                        return (
                            [(None, {"type": "ack", "order_id": order_id, "symbol": symbol, "action": "CANCEL", "status": "CANCELLED", "cancelled_qty": cancelled_qty})],
                            [update],
                        )

        return [(None, {"type": "reject", "order_id": order_id, "reason": "unknown_order"})], []


class ExchangeServer:
    """Multi-client NDJSON TCP server wrapping MatchingEngine."""

    def __init__(self, host: str = "0.0.0.0", port: int = 9000) -> None:
        self.host = host
        self.port = port
        self.engine = MatchingEngine()
        self._clients_lock = threading.Lock()
        self._clients: Dict[str, socket.socket] = {}
        self._owner_to_conn: Dict[str, socket.socket] = {}
        self._client_ids = itertools.count(1)
        self._stop_event = threading.Event()
        self._sock: Optional[socket.socket] = None
        self.bound_port: int = port

    def _send_json(self, conn: socket.socket, payload: dict) -> bool:
        try:
            data = (json.dumps(payload, separators=(",", ":")) + "\n").encode("utf-8")
            conn.sendall(data)
            return True
        except OSError:
            return False

    def _broadcast(self, events: List[dict]) -> None:
        if not events:
            return
        with self._clients_lock:
            targets = list(self._clients.items())
        dead: List[str] = []
        for cid, conn in targets:
            for ev in events:
                if not self._send_json(conn, ev):
                    dead.append(cid)
                    break
        if dead:
            with self._clients_lock:
                for cid in dead:
                    self._clients.pop(cid, None)

    def _client_loop(self, conn_id: str, conn: socket.socket) -> None:
        registered_owners: List[str] = [conn_id]
        with self._clients_lock:
            self._owner_to_conn[conn_id] = conn
        try:
            with conn, conn.makefile("r", encoding="utf-8", errors="replace") as reader:
                for raw_line in reader:
                    line = raw_line.strip()
                    if not line:
                        continue
                    if len(raw_line.encode("utf-8", errors="replace")) > 4096:
                        self._send_json(conn, {"type": "error", "order_id": None, "reason": "line_too_long"})
                        with self.engine._lock:
                            upd = self.engine.book_update("SIM")
                        self._send_json(conn, upd)
                        continue
                    try:
                        msg = json.loads(line)
                    except json.JSONDecodeError:
                        self._send_json(conn, {"type": "error", "order_id": None, "reason": "bad_json"})
                        with self.engine._lock:
                            upd = self.engine.book_update("SIM")
                        self._send_json(conn, upd)
                        continue
                    if not isinstance(msg, dict):
                        self._send_json(conn, {"type": "error", "order_id": None, "reason": "bad_json"})
                        with self.engine._lock:
                            upd = self.engine.book_update("SIM")
                        self._send_json(conn, upd)
                        continue

                    cid_field = msg.get("client_id")
                    if isinstance(cid_field, str) and cid_field.strip():
                        owner = cid_field.strip()
                        with self._clients_lock:
                            self._owner_to_conn[owner] = conn
                        if owner not in registered_owners:
                            registered_owners.append(owner)
                    else:
                        owner = conn_id

                    direct, broadcasts = self.engine.handle_message(owner, msg)
                    for target_owner, payload in direct:
                        if target_owner is None:
                            self._send_json(conn, payload)
                        else:
                            with self._clients_lock:
                                target_conn = self._owner_to_conn.get(target_owner)
                            if target_conn is not None and target_conn is not conn:
                                self._send_json(target_conn, payload)
                            elif target_conn is conn:
                                self._send_json(conn, payload)
                    self._broadcast(broadcasts)
        except OSError:
            pass
        finally:
            with self._clients_lock:
                self._clients.pop(conn_id, None)
                for ow in registered_owners:
                    if self._owner_to_conn.get(ow) is conn:
                        self._owner_to_conn.pop(ow, None)

    def start(self) -> None:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((self.host, self.port))
        sock.listen(64)
        sock.settimeout(0.5)
        self._sock = sock
        self.bound_port = sock.getsockname()[1]

    def serve_forever(self) -> None:
        if self._sock is None:
            self.start()
        assert self._sock is not None
        while not self._stop_event.is_set():
            try:
                conn, _ = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            cid = f"conn-{next(self._client_ids)}"
            with self._clients_lock:
                self._clients[cid] = conn
            t = threading.Thread(target=self._client_loop, args=(cid, conn), daemon=True)
            t.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
        with self._clients_lock:
            for conn in list(self._clients.values()):
                try:
                    conn.close()
                except OSError:
                    pass
            self._clients.clear()
            self._owner_to_conn.clear()


def main() -> None:
    parser = argparse.ArgumentParser(description="Paradox Singularity Contract 2 Exchange Server")
    parser.add_argument("--port", type=int, required=True, help="TCP port to listen on")
    parser.add_argument("--host", default="0.0.0.0", help="Host interface to bind")
    args = parser.parse_args()

    server = ExchangeServer(host=args.host, port=args.port)
    server.start()

    def _shutdown(_signum, _frame) -> None:
        server.stop()

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)
    try:
        server.serve_forever()
    finally:
        server.stop()


if __name__ == "__main__":
    main()
