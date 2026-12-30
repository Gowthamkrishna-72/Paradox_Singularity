"""Integration tests for Contract 2 NDJSON TCP exchange server and market-making bot."""

import json
import socket
import threading
import time
import unittest

from bots.main import MarketMakerBot
from exchange.main import ExchangeServer


class _LineClient:
    def __init__(self, host: str, port: int, timeout: float = 2.0) -> None:
        self.sock = socket.create_connection((host, port), timeout=timeout)
        self.sock.settimeout(timeout)
        self._reader = self.sock.makefile("r", encoding="utf-8")

    def send(self, payload: dict) -> None:
        self.sock.sendall((json.dumps(payload) + "\n").encode("utf-8"))

    def recv(self, skip_types: tuple[str, ...] = ("book_update",)) -> dict:
        while True:
            line = self._reader.readline()
            if not line:
                raise AssertionError("Socket closed before expected message")
            msg = json.loads(line)
            if msg.get("type") not in skip_types:
                return msg

    def send_and_recv(self, payload: dict) -> dict:
        self.send(payload)
        return self.recv()

    def close(self) -> None:
        try:
            self._reader.close()
        finally:
            self.sock.close()


class TestContract2ExchangeAndBot(unittest.TestCase):
    def setUp(self):
        self.server = ExchangeServer(host="127.0.0.1", port=0)
        self.server.start()
        self.port = self.server.bound_port
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.stop()
        self.thread.join(timeout=2.0)

    def test_four_concurrent_clients_match_and_cancel(self):
        clients = [_LineClient("127.0.0.1", self.port, timeout=2.0) for _ in range(4)]
        try:
            # Client 0 posts a resting sell order.
            ack = clients[0].send_and_recv(
                {"type": "new_order", "order_id": "s1", "symbol": "SIM", "side": "SELL", "order_type": "LIMIT", "price": 101.0, "qty": 10},
            )
            self.assertEqual(ack["type"], "ack")
            self.assertEqual(ack["status"], "ACCEPTED")

            # Duplicate ID rejected.
            dup = clients[1].send_and_recv(
                {"type": "new_order", "order_id": "s1", "symbol": "SIM", "side": "BUY", "order_type": "LIMIT", "price": 101.0, "qty": 5},
            )
            self.assertEqual(dup["type"], "reject")

            # Client 1 sends a crossing buy order -> partial fill at resting price 101.0.
            clients[1].send(
                {"type": "new_order", "order_id": "b1", "symbol": "SIM", "side": "BUY", "order_type": "LIMIT", "price": 102.0, "qty": 4},
            )
            received = [clients[1].recv(), clients[1].recv()]
            self.assertEqual(received[0]["type"], "ack")
            self.assertEqual(received[1]["type"], "fill")
            self.assertEqual(received[1]["price"], 101.0)
            self.assertEqual(received[1]["qty"], 4)

            # Client 2 cannot cancel Client 0's order.
            rej = clients[2].send_and_recv({"type": "cancel", "order_id": "s1"})
            self.assertEqual(rej["reason"], "not_owner")

            # Client 0 cancels remaining 6 shares (skip its maker fill first).
            clients[0].send({"type": "cancel", "order_id": "s1"})
            c0_events = []
            deadline = time.monotonic() + 2.0
            while time.monotonic() < deadline:
                ev = clients[0].recv()
                c0_events.append(ev)
                if ev.get("type") == "ack" and ev.get("action") == "CANCEL":
                    break
            cancel_ack = next(e for e in c0_events if e.get("action") == "CANCEL")
            self.assertEqual(cancel_ack["cancelled_qty"], 6)

            # Second cancel gets already_cancelled; unknown order gets unknown_order.
            c_again = clients[0].send_and_recv({"type": "cancel", "order_id": "s1"})
            self.assertEqual(c_again["reason"], "already_cancelled")
            c_unk = clients[0].send_and_recv({"type": "cancel", "order_id": "nope"})
            self.assertEqual(c_unk["reason"], "unknown_order")

            # Off-tick and bad_qty rejections.
            off_tick = clients[0].send_and_recv(
                {"type": "new_order", "order_id": "ot1", "symbol": "SIM", "side": "BUY", "order_type": "LIMIT", "price": 100.005, "qty": 1},
            )
            self.assertEqual(off_tick["reason"], "off_tick")
            bad_qty = clients[0].send_and_recv(
                {"type": "new_order", "order_id": "bq1", "symbol": "SIM", "side": "BUY", "order_type": "LIMIT", "price": 100.0, "qty": 0},
            )
            self.assertEqual(bad_qty["reason"], "bad_qty")

            # Reset clears book & IDs while preserving tick.
            rst = clients[0].send_and_recv({"type": "reset"})
            self.assertEqual(rst["action"], "RESET")
            self.assertEqual(rst["tick"], 0.01)
        finally:
            for c in clients:
                c.close()

    def test_market_making_bot_respects_position_limits(self):
        bot = MarketMakerBot(symbol="SIM", max_position=100)
        bot_thread = threading.Thread(target=bot.run, args=("127.0.0.1", self.port, 0.8), daemon=True)
        bot_thread.start()
        time.sleep(0.15)

        # Send a taker order that lifts the bot's resting ask.
        with socket.create_connection(("127.0.0.1", self.port), timeout=2.0) as taker:
            taker.settimeout(2.0)
            taker.sendall(
                (json.dumps({"type": "new_order", "order_id": "t1", "symbol": "SIM", "side": "BUY", "order_type": "MARKET", "qty": 3}) + "\n").encode("utf-8")
            )
            time.sleep(0.2)

        bot_thread.join(timeout=2.0)
        self.assertGreaterEqual(bot.fills_count, 1)
        self.assertLessEqual(abs(bot.position), 100)


if __name__ == "__main__":
    unittest.main()
