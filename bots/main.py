"""Horizon Contract 2 market-making bot CLI.

Connects to an exchange speaking NDJSON over TCP (--host {host} --port {port}),
quotes symmetric bid/ask liquidity around the mid/last price with linear
inventory skew, and strictly enforces the hard +/-100 unit position limit.

Note: Reconcile JSON field names with the official Starter Pack
docs/contract2_v1.md when available. See docs/contract2_v1.md in this repo.
"""

from __future__ import annotations

import argparse
import itertools
import json
import socket
import time
from typing import Optional

MAX_POSITION = 100
DEFAULT_SYMBOL = "SIM"
DEFAULT_REF_PRICE = 100.0
BASE_HALF_SPREAD = 1.0
INVENTORY_SKEW = 0.05
QUOTE_QTY = 5


class MarketMakerBot:
    """Simple inventory-aware market maker with strict +/-100 position guard."""

    def __init__(self, symbol: str = DEFAULT_SYMBOL, max_position: int = MAX_POSITION) -> None:
        self.symbol = symbol
        self.max_position = max_position
        self.position = 0
        self.cash = 0.0
        self.ref_price = DEFAULT_REF_PRICE
        self._id_gen = itertools.count(1)
        self.active_bid_id: Optional[str] = None
        self.active_ask_id: Optional[str] = None
        self.fills_count = 0

    def _next_id(self, side: str) -> str:
        return f"mm-{side}-{next(self._id_gen)}"

    def _send(self, sock: socket.socket, payload: dict) -> None:
        data = (json.dumps(payload, separators=(",", ":")) + "\n").encode("utf-8")
        sock.sendall(data)

    def _cancel_active(self, sock: socket.socket) -> None:
        if self.active_bid_id is not None:
            self._send(sock, {"type": "cancel", "order_id": self.active_bid_id})
            self.active_bid_id = None
        if self.active_ask_id is not None:
            self._send(sock, {"type": "cancel", "order_id": self.active_ask_id})
            self.active_ask_id = None

    def _place_quotes(self, sock: socket.socket) -> None:
        self._cancel_active(sock)
        skew = self.position * INVENTORY_SKEW
        bid_px = max(0.01, round(self.ref_price - BASE_HALF_SPREAD - skew, 2))
        ask_px = max(bid_px + 0.01, round(self.ref_price + BASE_HALF_SPREAD - skew, 2))

        can_buy = self.max_position - self.position
        if can_buy > 0:
            bid_qty = min(QUOTE_QTY, can_buy)
            self.active_bid_id = self._next_id("B")
            self._send(
                sock,
                {
                    "type": "new_order",
                    "order_id": self.active_bid_id,
                    "symbol": self.symbol,
                    "side": "BUY",
                    "order_type": "LIMIT",
                    "price": bid_px,
                    "qty": bid_qty,
                },
            )

        can_sell = self.max_position + self.position
        if can_sell > 0:
            ask_qty = min(QUOTE_QTY, can_sell)
            self.active_ask_id = self._next_id("S")
            self._send(
                sock,
                {
                    "type": "new_order",
                    "order_id": self.active_ask_id,
                    "symbol": self.symbol,
                    "side": "SELL",
                    "order_type": "LIMIT",
                    "price": ask_px,
                    "qty": ask_qty,
                },
            )

    def handle_event(self, ev: dict) -> bool:
        """Update local state from one exchange event; returns True if re-quote is useful."""
        etype = ev.get("type")
        if etype == "fill":
            qty = int(ev.get("qty", 0))
            px = float(ev.get("price", self.ref_price))
            side = str(ev.get("side", "")).upper()
            if side in ("BUY", "B"):
                self.position += qty
                self.cash -= qty * px
            elif side in ("SELL", "S"):
                self.position -= qty
                self.cash += qty * px
            self.fills_count += 1
            if abs(self.position) > self.max_position:
                raise RuntimeError(f"Inventory limit breached: {self.position}")
            self.ref_price = px
            return True

        if etype == "book_update":
            best_bid = ev.get("best_bid")
            best_ask = ev.get("best_ask")
            last_px = ev.get("last_price")
            if best_bid is not None and best_ask is not None:
                self.ref_price = (float(best_bid) + float(best_ask)) / 2.0
            elif last_px is not None:
                self.ref_price = float(last_px)
            return False

        return False

    def run(self, host: str, port: int, max_seconds: Optional[float] = None) -> None:
        start = time.monotonic()
        with socket.create_connection((host, port), timeout=10.0) as sock:
            sock.settimeout(1.0)
            self._send(sock, {"type": "snapshot", "symbol": self.symbol})
            self._place_quotes(sock)

            buffer = ""
            while True:
                if max_seconds is not None and (time.monotonic() - start) >= max_seconds:
                    break
                try:
                    chunk = sock.recv(4096)
                except socket.timeout:
                    continue
                if not chunk:
                    break
                buffer += chunk.decode("utf-8", errors="replace")
                should_requote = False
                while "\n" in buffer:
                    line, buffer = buffer.split("\n", 1)
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        ev = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if isinstance(ev, dict) and self.handle_event(ev):
                        should_requote = True
                if should_requote:
                    self._place_quotes(sock)


def main() -> None:
    parser = argparse.ArgumentParser(description="Paradox Singularity Market-Making Bot CLI")
    parser.add_argument("--host", required=True, help="Exchange host")
    parser.add_argument("--port", type=int, required=True, help="Exchange TCP port")
    parser.add_argument("--symbol", default=DEFAULT_SYMBOL, help="Symbol to quote")
    args = parser.parse_args()

    bot = MarketMakerBot(symbol=args.symbol)
    bot.run(host=args.host, port=args.port)


if __name__ == "__main__":
    main()
