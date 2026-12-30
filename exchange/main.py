"""Contract 2 v1.0 matching engine server (NDJSON over TCP).

Implements the exact wire format from GAURAVSVNIT/Singularity_Starter_Pack
docs/contract2_v1.md:
- UTF-8 JSON lines ending in '\n', max 4096 bytes including newline
- Integer prices in paise (tick in {1, 5, 10}; default 1)
- Integer order_id issued by engine, per-connection client_id (1..32 chars)
- Exact message ordering: ack -> fill(s) (incoming then resting) -> cancelled -> book_update
- book_update sent after EVERY inbound message (including rejected, malformed, reset)
- reset returns book_update(seq=0) to every client with NO ack
- No book_update on connect or disconnect; disconnected orders remain resting
"""

from __future__ import annotations

import argparse
import itertools
import json
import signal
import socket
import threading
from collections import defaultdict
from dataclasses import dataclass
from typing import Dict, List, Optional, Set, Tuple

MAX_LINE_BYTES = 4096
VALID_TICKS = {1, 5, 10}


def _is_strict_int(val: object) -> bool:
    return isinstance(val, int) and not isinstance(val, bool)


@dataclass
class RestingOrder:
    order_id: int
    side: str  # "buy" or "sell"
    price: int  # integer paise
    remaining: int
    seq: int
    conn_id: int


class MatchingEngine:
    """Thread-safe Contract 2 v1.0 FIFO price-time priority matching engine."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._tick: int = 1
        self._book_seq: int = 0
        self._order_seq = itertools.count(1)
        self._arrival_seq = itertools.count(1)
        self._trade_seq = itertools.count(1)
        self._last_trade: Optional[int] = None

        self._bids: List[RestingOrder] = []
        self._asks: List[RestingOrder] = []
        # order_id -> (conn_id, status: "open"|"filled"|"cancelled")
        self._orders_meta: Dict[int, Tuple[int, str]] = {}
        # conn_id -> set of used client_ids since last reset (accepted OR rejected)
        self._used_client_ids: Dict[int, Set[str]] = defaultdict(set)

    def _top_levels(self, orders: List[RestingOrder], reverse: bool) -> List[List[int]]:
        agg: Dict[int, int] = defaultdict(int)
        for o in orders:
            agg[o.price] += o.remaining
        prices = sorted(agg.keys(), reverse=reverse)[:5]
        return [[px, agg[px]] for px in prices]

    def _make_book_update(self, increment: bool = True) -> dict:
        if increment:
            self._book_seq += 1
        return {
            "type": "book_update",
            "seq": self._book_seq,
            "bids": self._top_levels(self._bids, reverse=True),
            "asks": self._top_levels(self._asks, reverse=False),
            "last_trade": self._last_trade,
        }

    def _malformed(self) -> Tuple[List[Tuple[int, dict]], List[dict]]:
        # Caller must pass conn_id when sending; sentinel -1 means requester.
        with self._lock:
            upd = self._make_book_update(increment=True)
        return [(-1, {"type": "error", "reason": "malformed"})], [upd]

    def handle_raw_line(self, conn_id: int, raw: bytes) -> Tuple[List[Tuple[int, dict]], List[dict]]:
        if len(raw) > MAX_LINE_BYTES or not raw.endswith(b"\n"):
            return self._malformed()
        if raw.startswith(b"\xef\xbb\xbf"):
            return self._malformed()
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            return self._malformed()
        line = text[:-1]
        if line.endswith("\r"):
            line = line[:-1]
        try:
            msg = json.loads(line)
        except (json.JSONDecodeError, ValueError):
            return self._malformed()
        if not isinstance(msg, dict):
            return self._malformed()

        mtype = msg.get("type")
        if mtype == "new_order":
            return self._handle_new_order(conn_id, msg)
        if mtype == "cancel":
            return self._handle_cancel(conn_id, msg)
        if mtype == "reset":
            return self._handle_reset(msg)
        return self._malformed()

    def _handle_reset(self, msg: dict) -> Tuple[List[Tuple[int, dict]], List[dict]]:
        has_tick = "tick" in msg and msg["tick"] is not None
        if "tick" in msg:
            tval = msg["tick"]
            if not _is_strict_int(tval) or tval not in VALID_TICKS:
                return self._malformed()
        with self._lock:
            if has_tick:
                self._tick = int(msg["tick"])
            self._bids.clear()
            self._asks.clear()
            self._orders_meta.clear()
            self._used_client_ids.clear()
            self._last_trade = None
            self._book_seq = 0
            self._order_seq = itertools.count(1)
            self._arrival_seq = itertools.count(1)
            self._trade_seq = itertools.count(1)
            upd = self._make_book_update(increment=False)
        # No ack on reset; only book_update with seq=0 to every client.
        return [], [upd]

    def _handle_new_order(self, conn_id: int, msg: dict) -> Tuple[List[Tuple[int, dict]], List[dict]]:
        # Malformed checks first
        client_id = msg.get("client_id")
        if not isinstance(client_id, str) or not (1 <= len(client_id) <= 32):
            return self._malformed()

        order_type = msg.get("order_type", "limit")
        if order_type not in ("limit", "market"):
            return self._malformed()

        with self._lock:
            used = self._used_client_ids[conn_id]
            # Validate in exact Contract 2 priority order
            side = msg.get("side")
            reject_reason: Optional[str] = None
            if side not in ("buy", "sell"):
                reject_reason = "bad_side"
            elif not _is_strict_int(msg.get("qty")) or msg["qty"] < 1:
                reject_reason = "bad_qty"
            elif order_type == "limit" and (not _is_strict_int(msg.get("price")) or msg["price"] <= 0):
                reject_reason = "bad_price"
            elif order_type == "limit" and (msg["price"] % self._tick != 0):
                reject_reason = "off_tick"
            elif client_id in used:
                reject_reason = "duplicate_client_id"

            # Rejected order STILL consumes client_id (ME-26)
            used.add(client_id)

            if reject_reason is not None:
                upd = self._make_book_update(increment=True)
                return [
                    (
                        conn_id,
                        {
                            "type": "ack",
                            "for": "new_order",
                            "client_id": client_id,
                            "status": "rejected",
                            "reason": reject_reason,
                        },
                    )
                ], [upd]

            order_id = next(self._order_seq)
            remaining = int(msg["qty"])
            price = int(msg["price"]) if order_type == "limit" else 0
            self._orders_meta[order_id] = (conn_id, "open")

            direct: List[Tuple[int, dict]] = [
                (
                    conn_id,
                    {
                        "type": "ack",
                        "for": "new_order",
                        "client_id": client_id,
                        "order_id": order_id,
                        "status": "accepted",
                    },
                )
            ]

            opp_book = self._asks if side == "buy" else self._bids
            while remaining > 0 and opp_book:
                if side == "buy":
                    best = min(opp_book, key=lambda o: (o.price, o.seq))
                    if order_type == "limit" and best.price > price:
                        break
                else:
                    best = max(opp_book, key=lambda o: (o.price, -o.seq))
                    if order_type == "limit" and best.price < price:
                        break

                fill_qty = min(remaining, best.remaining)
                fill_px = best.price
                trade_id = next(self._trade_seq)
                remaining -= fill_qty
                best.remaining -= fill_qty
                self._last_trade = fill_px

                # Incoming fill FIRST, then resting fill (clarified)
                direct.append(
                    (
                        conn_id,
                        {
                            "type": "fill",
                            "order_id": order_id,
                            "trade_id": trade_id,
                            "side": side,
                            "price": fill_px,
                            "qty": fill_qty,
                            "remaining": remaining,
                        },
                    )
                )
                direct.append(
                    (
                        best.conn_id,
                        {
                            "type": "fill",
                            "order_id": best.order_id,
                            "trade_id": trade_id,
                            "side": best.side,
                            "price": fill_px,
                            "qty": fill_qty,
                            "remaining": best.remaining,
                        },
                    )
                )

                if best.remaining == 0:
                    self._orders_meta[best.order_id] = (best.conn_id, "filled")
                    opp_book.remove(best)

            if remaining > 0 and order_type == "limit":
                own_book = self._bids if side == "buy" else self._asks
                own_book.append(
                    RestingOrder(
                        order_id=order_id,
                        side=side,
                        price=price,
                        remaining=remaining,
                        seq=next(self._arrival_seq),
                        conn_id=conn_id,
                    )
                )
            elif remaining > 0 and order_type == "market":
                self._orders_meta[order_id] = (conn_id, "cancelled")
                direct.append(
                    (
                        conn_id,
                        {
                            "type": "cancelled",
                            "order_id": order_id,
                            "remaining": remaining,
                            "reason": "market_unfilled",
                        },
                    )
                )
            else:
                self._orders_meta[order_id] = (conn_id, "filled")

            upd = self._make_book_update(increment=True)
            return direct, [upd]

    def _handle_cancel(self, conn_id: int, msg: dict) -> Tuple[List[Tuple[int, dict]], List[dict]]:
        raw_oid = msg.get("order_id")
        if not _is_strict_int(raw_oid):
            return self._malformed()
        oid = int(raw_oid)

        with self._lock:
            meta = self._orders_meta.get(oid)
            if meta is None:
                upd = self._make_book_update(increment=True)
                return [
                    (
                        conn_id,
                        {
                            "type": "ack",
                            "for": "cancel",
                            "order_id": oid,
                            "status": "rejected",
                            "reason": "unknown_order",
                        },
                    )
                ], [upd]

            owner_conn, status = meta
            if status == "filled":
                upd = self._make_book_update(increment=True)
                return [
                    (
                        conn_id,
                        {
                            "type": "ack",
                            "for": "cancel",
                            "order_id": oid,
                            "status": "rejected",
                            "reason": "already_filled",
                        },
                    )
                ], [upd]
            if status == "cancelled":
                upd = self._make_book_update(increment=True)
                return [
                    (
                        conn_id,
                        {
                            "type": "ack",
                            "for": "cancel",
                            "order_id": oid,
                            "status": "rejected",
                            "reason": "already_cancelled",
                        },
                    )
                ], [upd]
            if owner_conn != conn_id:
                upd = self._make_book_update(increment=True)
                return [
                    (
                        conn_id,
                        {
                            "type": "ack",
                            "for": "cancel",
                            "order_id": oid,
                            "status": "rejected",
                            "reason": "not_owner",
                        },
                    )
                ], [upd]

            removed_qty = 0
            for book in (self._bids, self._asks):
                for idx, order in enumerate(book):
                    if order.order_id == oid:
                        removed_qty = order.remaining
                        del book[idx]
                        break
            self._orders_meta[oid] = (owner_conn, "cancelled")
            upd = self._make_book_update(increment=True)
            return [
                (
                    conn_id,
                    {
                        "type": "ack",
                        "for": "cancel",
                        "order_id": oid,
                        "status": "cancelled",
                        "remaining": removed_qty,
                    },
                )
            ], [upd]


class ExchangeServer:
    """Multi-client Contract 2 v1.0 TCP NDJSON server."""

    def __init__(self, host: str = "0.0.0.0", port: int = 9000) -> None:
        self.host = host
        self.port = port
        self.engine = MatchingEngine()
        self._clients_lock = threading.Lock()
        self._clients: Dict[int, socket.socket] = {}
        self._client_locks: Dict[int, threading.Lock] = {}
        self._conn_ids = itertools.count(1)
        self._stop_event = threading.Event()
        self._sock: Optional[socket.socket] = None
        self.bound_port: int = port

    def _send_json(self, conn_id: int, payload: dict) -> bool:
        with self._clients_lock:
            conn = self._clients.get(conn_id)
            lock = self._client_locks.get(conn_id)
        if conn is None or lock is None:
            return False
        data = (json.dumps(payload, separators=(",", ":")) + "\n").encode("utf-8")
        try:
            with lock:
                conn.sendall(data)
            return True
        except OSError:
            return False

    def _broadcast(self, events: List[dict]) -> None:
        if not events:
            return
        with self._clients_lock:
            cids = list(self._clients.keys())
        for cid in cids:
            for ev in events:
                if not self._send_json(cid, ev):
                    break

    def _client_loop(self, conn_id: int, conn: socket.socket) -> None:
        buf = bytearray()
        dropping = False
        try:
            while not self._stop_event.is_set():
                try:
                    chunk = conn.recv(4096)
                except socket.timeout:
                    continue
                if not chunk:
                    break
                buf.extend(chunk)

                while True:
                    nl = buf.find(b"\n")
                    if nl == -1:
                        if dropping:
                            buf.clear()
                        elif len(buf) > MAX_LINE_BYTES:
                            # Mark line oversized and discard until its terminating newline
                            dropping = True
                            buf.clear()
                        break

                    raw_line = bytes(buf[: nl + 1])
                    del buf[: nl + 1]
                    if dropping:
                        dropping = False
                        direct, broadcasts = self.engine._malformed()
                    else:
                        direct, broadcasts = self.engine.handle_raw_line(conn_id, raw_line)
                    for target_cid, payload in direct:
                        cid = conn_id if target_cid == -1 else target_cid
                        self._send_json(cid, payload)
                    self._broadcast(broadcasts)
        except OSError:
            pass
        finally:
            with self._clients_lock:
                self._clients.pop(conn_id, None)
                self._client_locks.pop(conn_id, None)
            try:
                conn.close()
            except OSError:
                pass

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
            conn.settimeout(1.0)
            cid = next(self._conn_ids)
            with self._clients_lock:
                self._clients[cid] = conn
                self._client_locks[cid] = threading.Lock()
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
            self._client_locks.clear()


def main() -> None:
    parser = argparse.ArgumentParser(description="Paradox Singularity Contract 2 v1.0 Exchange Server")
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
