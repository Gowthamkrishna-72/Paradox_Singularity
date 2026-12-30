"""Horizon Contract 2 TCP JSON-line matching engine server.

Implements a multi-client, price-time priority (FIFO) exchange matching engine
speaking NDJSON over TCP, matching Genesis 2.0 Guide 02 (Week 2 preview) and
the Singularity Submission Guide (--port {port}, >= 4 concurrent connections).

Note: Reconcile JSON field names with the official Starter Pack
docs/contract2_v1.md when available. See docs/contract2_v1.md in this repo.
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
import signal
import socket
import threading
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple


@dataclass
class RestingOrder:
    order_id: str
    symbol: str
    side: str  # "B" or "S"
    price: float
    qty: int
    seq: int
    client_id: int


class MatchingEngine:
    """Thread-safe FIFO price-time priority matching engine."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._seq = itertools.count(1)
        self._seen_ids: set[str] = set()
        # symbol -> list of resting orders in arrival order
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

    def _book_update(self, symbol: str) -> dict:
        orders = self._books.get(symbol, [])
        bids = [o for o in orders if o.side == "B"]
        asks = [o for o in orders if o.side == "S"]
        best_bid = max((o.price for o in bids), default=None)
        best_ask = min((o.price for o in asks), default=None)
        best_bid_qty = sum(o.qty for o in bids if o.price == best_bid) if best_bid is not None else 0
        best_ask_qty = sum(o.qty for o in asks if o.price == best_ask) if best_ask is not None else 0
        return {
            "type": "book_update",
            "symbol": symbol,
            "best_bid": best_bid,
            "best_bid_qty": best_bid_qty,
            "best_ask": best_ask,
            "best_ask_qty": best_ask_qty,
            "last_price": self._last_price.get(symbol),
        }

    def handle_message(self, client_id: int, msg: dict) -> Tuple[List[Tuple[int, dict]], List[dict]]:
        """Process one JSON message.

        Returns (direct_events, broadcast_events), where direct_events is a list
        of (target_client_id, payload) tuples.
        """
        mtype = msg.get("type")
        if mtype == "new_order":
            return self._handle_new_order(client_id, msg)
        if mtype == "cancel":
            return self._handle_cancel(client_id, msg)
        if mtype == "ping":
            return [(client_id, {"type": "pong"})], []
        if mtype == "snapshot":
            symbol = str(msg.get("symbol", "SIM"))
            with self._lock:
                return [(client_id, self._book_update(symbol))], []
        return [(client_id, {"type": "reject", "order_id": msg.get("order_id"), "reason": "Unknown message type"})], []

    def _handle_new_order(self, client_id: int, msg: dict) -> Tuple[List[Tuple[int, dict]], List[dict]]:
        order_id = msg.get("order_id")
        if not isinstance(order_id, str) or not order_id.strip():
            return [(client_id, {"type": "reject", "order_id": order_id, "reason": "Invalid order_id"})], []
        order_id = order_id.strip()

        symbol = msg.get("symbol", "SIM")
        if not isinstance(symbol, str) or not symbol.strip():
            return [(client_id, {"type": "reject", "order_id": order_id, "reason": "Invalid symbol"})], []
        symbol = symbol.strip()

        side = self._normalize_side(msg.get("side"))
        if side is None:
            return [(client_id, {"type": "reject", "order_id": order_id, "reason": "Invalid side"})], []

        order_type = str(msg.get("order_type", "LIMIT")).strip().upper()
        if order_type not in ("LIMIT", "MARKET"):
            return [(client_id, {"type": "reject", "order_id": order_id, "reason": "Invalid order_type"})], []

        raw_qty = msg.get("qty")
        if isinstance(raw_qty, bool) or not isinstance(raw_qty, (int, float)) or int(raw_qty) != raw_qty or int(raw_qty) <= 0:
            return [(client_id, {"type": "reject", "order_id": order_id, "reason": "Invalid qty"})], []
        remaining = int(raw_qty)

        price = 0.0
        if order_type == "LIMIT":
            raw_price = msg.get("price")
            if isinstance(raw_price, bool) or not isinstance(raw_price, (int, float)):
                return [(client_id, {"type": "reject", "order_id": order_id, "reason": "Invalid price"})], []
            price = float(raw_price)
            if not math.isfinite(price) or price <= 0.0:
                return [(client_id, {"type": "reject", "order_id": order_id, "reason": "Price must be positive"})], []

        direct: List[Tuple[int, dict]] = []
        with self._lock:
            if order_id in self._seen_ids:
                return [(client_id, {"type": "reject", "order_id": order_id, "reason": "Duplicate order_id"})], []
            self._seen_ids.add(order_id)

            book = self._books.setdefault(symbol, [])
            direct.append((
                client_id,
                {"type": "ack", "order_id": order_id, "symbol": symbol, "action": "NEW", "status": "ACCEPTED", "remaining_qty": remaining},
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
                    client_id,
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
                    best.client_id,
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
                    book.remove(best)

            if remaining > 0 and order_type == "LIMIT":
                book.append(
                    RestingOrder(
                        order_id=order_id,
                        symbol=symbol,
                        side=side,
                        price=price,
                        qty=remaining,
                        seq=next(self._seq),
                        client_id=client_id,
                    )
                )

            update = self._book_update(symbol)

        return direct, [update]

    def _handle_cancel(self, client_id: int, msg: dict) -> Tuple[List[Tuple[int, dict]], List[dict]]:
        order_id = msg.get("order_id")
        if not isinstance(order_id, str) or not order_id.strip():
            return [(client_id, {"type": "reject", "order_id": order_id, "reason": "Invalid order_id"})], []
        order_id = order_id.strip()

        with self._lock:
            for symbol, book in self._books.items():
                for idx, order in enumerate(book):
                    if order.order_id == order_id:
                        if order.client_id != client_id:
                            return [(client_id, {"type": "reject", "order_id": order_id, "reason": "Not order owner"})], []
                        cancelled_qty = order.qty
                        del book[idx]
                        update = self._book_update(symbol)
                        return (
                            [(client_id, {"type": "ack", "order_id": order_id, "symbol": symbol, "action": "CANCEL", "status": "CANCELLED", "cancelled_qty": cancelled_qty})],
                            [update],
                        )

        return [(client_id, {"type": "reject", "order_id": order_id, "reason": "Order not found"})], []


class ExchangeServer:
    """Multi-client NDJSON TCP server wrapping MatchingEngine."""

    def __init__(self, host: str = "0.0.0.0", port: int = 9000) -> None:
        self.host = host
        self.port = port
        self.engine = MatchingEngine()
        self._clients_lock = threading.Lock()
        self._clients: Dict[int, socket.socket] = {}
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
        dead: List[int] = []
        for cid, conn in targets:
            for ev in events:
                if not self._send_json(conn, ev):
                    dead.append(cid)
                    break
        if dead:
            with self._clients_lock:
                for cid in dead:
                    self._clients.pop(cid, None)

    def _client_loop(self, client_id: int, conn: socket.socket) -> None:
        try:
            with conn, conn.makefile("r", encoding="utf-8", errors="replace") as reader:
                for raw_line in reader:
                    line = raw_line.strip()
                    if not line:
                        continue
                    try:
                        msg = json.loads(line)
                    except json.JSONDecodeError:
                        self._send_json(conn, {"type": "reject", "order_id": None, "reason": "Malformed JSON"})
                        continue
                    if not isinstance(msg, dict):
                        self._send_json(conn, {"type": "reject", "order_id": None, "reason": "JSON payload must be an object"})
                        continue

                    direct, broadcasts = self.engine.handle_message(client_id, msg)
                    for target_id, payload in direct:
                        with self._clients_lock:
                            target_conn = self._clients.get(target_id)
                        if target_conn is not None:
                            self._send_json(target_conn, payload)
                    self._broadcast(broadcasts)
        except OSError:
            pass
        finally:
            with self._clients_lock:
                self._clients.pop(client_id, None)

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
            cid = next(self._client_ids)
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
