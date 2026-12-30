"""Contract 2 v1.0 market-making bot CLI.

Connects to the Event Horizon simulator (--host {host} --port {port}) speaking
NDJSON over TCP as defined in GAURAVSVNIT/Singularity_Starter_Pack
docs/contract2_v1.md:
- Receives: session_start, ack, fill, cancelled, book_update, step, frozen, session_end
- Sends: up to max_msgs_per_step new_order/cancel messages, then {"type":"end_step","n":n}
- Prices are integers in paise aligned to session tick (1, 5, or 10)
- Strictly respects |inventory| <= max_inventory (100) including open resting qty
"""

from __future__ import annotations

import argparse
import itertools
import json
import socket
from typing import Dict, Optional, Tuple


class MarketMakerBot:
    """Inventory-aware Contract 2 v1.0 market maker."""

    def __init__(self) -> None:
        self.tick: int = 5
        self.max_inventory: int = 100
        self.max_msgs_per_step: int = 5
        self.inventory: int = 0
        self.ref_price: Optional[int] = None
        self.best_bid: Optional[int] = None
        self.best_ask: Optional[int] = None
        self.last_trade: Optional[int] = None
        self.fills_count: int = 0
        self.largest_abs_inventory: int = 0

        self._cid_gen = itertools.count(1)
        # client_id -> (side, price, qty) pending ack
        self._pending: Dict[str, Tuple[str, int, int]] = {}
        # order_id -> (side, price, remaining)
        self._open_orders: Dict[int, Tuple[str, int, int]] = {}
        self.active_bid_id: Optional[int] = None
        self.active_ask_id: Optional[int] = None

    def _round_to_tick(self, px: float) -> int:
        t = max(1, self.tick)
        return max(t, int(round(px / t)) * t)

    def _floor_to_tick(self, px: float) -> int:
        t = max(1, self.tick)
        return max(t, (int(px) // t) * t)

    def _ceil_to_tick(self, px: float) -> int:
        t = max(1, self.tick)
        return max(t, ((int(px) + t - 1) // t) * t)

    def _next_client_id(self, side: str) -> str:
        return f"m-{side[0]}-{next(self._cid_gen)}"

    def _send(self, sock: socket.socket, payload: dict) -> None:
        data = (json.dumps(payload, separators=(",", ":")) + "\n").encode("utf-8")
        sock.sendall(data)

    def _open_qty(self, side: str) -> int:
        total = sum(qty for s, _, qty in self._open_orders.values() if s == side)
        total += sum(qty for s, _, qty in self._pending.values() if s == side)
        return total

    def handle_message(self, sock: socket.socket, msg: dict) -> bool:
        """Process one inbound simulator message. Returns False when session ends."""
        mtype = msg.get("type")

        if mtype == "session_start":
            self.tick = int(msg.get("tick", 1))
            self.max_inventory = int(msg.get("max_inventory", 100))
            self.max_msgs_per_step = int(msg.get("max_msgs_per_step", 5))
            return True

        if mtype == "ack":
            if msg.get("for") == "new_order":
                cid = msg.get("client_id")
                info = self._pending.pop(cid, None) if isinstance(cid, str) else None
                if msg.get("status") == "accepted" and info is not None:
                    oid = msg.get("order_id")
                    if isinstance(oid, int):
                        self._open_orders[oid] = info
                        if info[0] == "buy":
                            self.active_bid_id = oid
                        else:
                            self.active_ask_id = oid
            elif msg.get("for") == "cancel" and msg.get("status") == "cancelled":
                oid = msg.get("order_id")
                if isinstance(oid, int):
                    self._open_orders.pop(oid, None)
                    if self.active_bid_id == oid:
                        self.active_bid_id = None
                    if self.active_ask_id == oid:
                        self.active_ask_id = None
            return True

        if mtype == "fill":
            oid = msg.get("order_id")
            qty = int(msg.get("qty", 0))
            rem = int(msg.get("remaining", 0))
            side = msg.get("side")
            px = msg.get("price")
            if isinstance(px, int):
                self.last_trade = px
            if side == "buy":
                self.inventory += qty
            elif side == "sell":
                self.inventory -= qty
            self.fills_count += 1
            self.largest_abs_inventory = max(self.largest_abs_inventory, abs(self.inventory))
            if isinstance(oid, int):
                if rem <= 0:
                    self._open_orders.pop(oid, None)
                    if self.active_bid_id == oid:
                        self.active_bid_id = None
                    if self.active_ask_id == oid:
                        self.active_ask_id = None
                elif oid in self._open_orders:
                    s, p, _ = self._open_orders[oid]
                    self._open_orders[oid] = (s, p, rem)
            return True

        if mtype == "cancelled":
            oid = msg.get("order_id")
            if isinstance(oid, int):
                self._open_orders.pop(oid, None)
                if self.active_bid_id == oid:
                    self.active_bid_id = None
                if self.active_ask_id == oid:
                    self.active_ask_id = None
            return True

        if mtype == "book_update":
            bids = msg.get("bids") or []
            asks = msg.get("asks") or []
            self.best_bid = int(bids[0][0]) if bids else None
            self.best_ask = int(asks[0][0]) if asks else None
            lt = msg.get("last_trade")
            if isinstance(lt, int):
                self.last_trade = lt
            if self.best_bid is not None and self.best_ask is not None:
                self.ref_price = (self.best_bid + self.best_ask) // 2
            elif self.last_trade is not None:
                self.ref_price = self.last_trade
            elif self.best_bid is not None:
                self.ref_price = self.best_bid
            elif self.best_ask is not None:
                self.ref_price = self.best_ask
            return True

        if mtype == "step":
            step_n = msg.get("n", 0)
            if "inventory" in msg and isinstance(msg["inventory"], int):
                self.inventory = msg["inventory"]
                self.largest_abs_inventory = max(self.largest_abs_inventory, abs(self.inventory))
            self._on_step(sock)
            self._send(sock, {"type": "end_step", "n": step_n})
            return True

        if mtype in ("session_end", "frozen"):
            return False

        return True

    def _on_step(self, sock: socket.socket) -> None:
        if self.ref_price is None:
            return

        budget = max(0, self.max_msgs_per_step)
        t = max(1, self.tick)
        half_spread = max(2 * t, self._round_to_tick(self.ref_price * 0.002))
        skew = self._round_to_tick(self.inventory * t * 0.25) if self.inventory != 0 else 0
        # Positive inventory shifts quotes downward to encourage selling.
        bid_px = self._floor_to_tick(self.ref_price - half_spread - skew)
        ask_px = self._ceil_to_tick(self.ref_price + half_spread - skew)
        if ask_px <= bid_px:
            ask_px = bid_px + t

        quote_qty = 2
        # Worst-case inventory guard including resting + pending orders.
        buy_room = self.max_inventory - (self.inventory + self._open_qty("buy"))
        sell_room = self.max_inventory + (self.inventory - self._open_qty("sell"))

        # Cancel stale quotes if moved >= 2 ticks or approaching inventory limit.
        if self.active_bid_id is not None and self.active_bid_id in self._open_orders and budget > 0:
            _, cur_bp, _ = self._open_orders[self.active_bid_id]
            if abs(cur_bp - bid_px) >= 2 * t or (self.inventory + self._open_qty("buy") > self.max_inventory):
                self._send(sock, {"type": "cancel", "order_id": self.active_bid_id})
                self.active_bid_id = None
                budget -= 1

        if self.active_ask_id is not None and self.active_ask_id in self._open_orders and budget > 0:
            _, cur_ap, _ = self._open_orders[self.active_ask_id]
            if abs(cur_ap - ask_px) >= 2 * t or (self.inventory - self._open_qty("sell") < -self.max_inventory):
                self._send(sock, {"type": "cancel", "order_id": self.active_ask_id})
                self.active_ask_id = None
                budget -= 1

        if self.active_bid_id is None and budget > 0 and buy_room >= quote_qty:
            qty = min(quote_qty, buy_room)
            cid = self._next_client_id("buy")
            self._pending[cid] = ("buy", bid_px, qty)
            self._send(
                sock,
                {"type": "new_order", "client_id": cid, "side": "buy", "price": bid_px, "qty": qty},
            )
            budget -= 1

        if self.active_ask_id is None and budget > 0 and sell_room >= quote_qty:
            qty = min(quote_qty, sell_room)
            cid = self._next_client_id("sell")
            self._pending[cid] = ("sell", ask_px, qty)
            self._send(
                sock,
                {"type": "new_order", "client_id": cid, "side": "sell", "price": ask_px, "qty": qty},
            )
            budget -= 1

    def run(self, host: str, port: int) -> None:
        with socket.create_connection((host, port), timeout=30.0) as sock:
            sock.settimeout(30.0)
            buf = ""
            while True:
                chunk = sock.recv(4096)
                if not chunk:
                    break
                buf += chunk.decode("utf-8", errors="replace")
                while "\n" in buf:
                    line, buf = buf.split("\n", 1)
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        msg = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if isinstance(msg, dict) and not self.handle_message(sock, msg):
                        return


def main() -> None:
    parser = argparse.ArgumentParser(description="Paradox Singularity Contract 2 v1.0 Market-Making Bot")
    parser.add_argument("--host", required=True, help="Simulator host")
    parser.add_argument("--port", type=int, required=True, help="Simulator TCP port")
    args = parser.parse_args()

    bot = MarketMakerBot()
    bot.run(host=args.host, port=args.port)


if __name__ == "__main__":
    main()
