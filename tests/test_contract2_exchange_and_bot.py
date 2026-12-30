"""Integration tests for Contract 2 NDJSON TCP exchange server and market-making bot."""

import json
import socket
import threading
import time
import unittest

from bots.main import MarketMakerBot
from exchange.main import ExchangeServer


def _recv_until(sock: socket.socket, skip_types: tuple[str, ...] = ("book_update",)) -> dict:
    with sock.makefile("r", encoding="utf-8") as r:
        while True:
            line = r.readline()
            if not line:
                raise AssertionError("Socket closed before expected message")
            msg = json.loads(line)
            if msg.get("type") not in skip_types:
                return msg


def _send_and_recv(sock: socket.socket, payload: dict) -> dict:
    sock.sendall((json.dumps(payload) + "\n").encode("utf-8"))
    return _recv_until(sock)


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
        sockets = [socket.create_connection(("127.0.0.1", self.port), timeout=2.0) for _ in range(4)]
        try:
            for s in sockets:
                s.settimeout(2.0)

            # Client 0 posts a resting sell order.
            ack = _send_and_recv(
                sockets[0],
                {"type": "new_order", "order_id": "s1", "symbol": "SIM", "side": "SELL", "order_type": "LIMIT", "price": 101.0, "qty": 10},
            )
            self.assertEqual(ack["type"], "ack")
            self.assertEqual(ack["status"], "ACCEPTED")

            # Duplicate ID rejected.
            dup = _send_and_recv(
                sockets[1],
                {"type": "new_order", "order_id": "s1", "symbol": "SIM", "side": "BUY", "order_type": "LIMIT", "price": 101.0, "qty": 5},
            )
            self.assertEqual(dup["type"], "reject")

            # Client 1 sends a crossing buy order -> partial fill at resting price 101.0.
            sockets[1].sendall(
                (json.dumps({"type": "new_order", "order_id": "b1", "symbol": "SIM", "side": "BUY", "order_type": "LIMIT", "price": 102.0, "qty": 4}) + "\n").encode("utf-8")
            )
            received = [_recv_until(sockets[1]), _recv_until(sockets[1])]
            self.assertEqual(received[0]["type"], "ack")
            self.assertEqual(received[1]["type"], "fill")
            self.assertEqual(received[1]["price"], 101.0)
            self.assertEqual(received[1]["qty"], 4)

            # Client 2 cannot cancel Client 0's order.
            rej = _send_and_recv(sockets[2], {"type": "cancel", "order_id": "s1"})
            self.assertEqual(rej["type"], "reject")

            # Client 0 cancels remaining 6 shares.
            sockets[0].sendall((json.dumps({"type": "cancel", "order_id": "s1"}) + "\n").encode("utf-8"))
            c0_events = []
            with sockets[0].makefile("r", encoding="utf-8") as r:
                deadline = time.monotonic() + 2.0
                while time.monotonic() < deadline:
                    ev = json.loads(r.readline())
                    c0_events.append(ev)
                    if ev.get("type") == "ack" and ev.get("action") == "CANCEL":
                        break
            cancel_ack = next(e for e in c0_events if e.get("action") == "CANCEL")
            self.assertEqual(cancel_ack["cancelled_qty"], 6)
        finally:
            for s in sockets:
                s.close()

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
