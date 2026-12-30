"""Integration tests for exact Contract 2 v1.0 exchange server and market-making bot."""

import json
import socket
import threading
import unittest

from bots.main import MarketMakerBot
from exchange.main import ExchangeServer


class _LineClient:
    def __init__(self, host: str, port: int, timeout: float = 2.0) -> None:
        self.sock = socket.create_connection((host, port), timeout=timeout)
        self.sock.settimeout(timeout)
        self._reader = self.sock.makefile("r", encoding="utf-8")

    def send(self, payload: dict) -> None:
        self.sock.sendall((json.dumps(payload, separators=(",", ":")) + "\n").encode("utf-8"))

    def send_raw(self, raw: bytes) -> None:
        self.sock.sendall(raw)

    def recv(self) -> dict:
        line = self._reader.readline()
        if not line:
            raise AssertionError("Socket closed before expected message")
        return json.loads(line)

    def close(self) -> None:
        try:
            self._reader.close()
        finally:
            self.sock.close()


class TestContract2V1ExchangeAndBot(unittest.TestCase):
    def setUp(self):
        self.server = ExchangeServer(host="127.0.0.1", port=0)
        self.server.start()
        self.port = self.server.bound_port
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.stop()
        self.thread.join(timeout=2.0)

    def test_contract2_full_lifecycle(self):
        # Match Contract 2 connection handshake: open c1, reset & wait, then open c2, reset & wait.
        c1 = _LineClient("127.0.0.1", self.port)
        c1.send({"type": "reset", "tick": 5})
        u1 = c1.recv()
        self.assertEqual(u1, {"type": "book_update", "seq": 0, "bids": [], "asks": [], "last_trade": None})

        c2 = _LineClient("127.0.0.1", self.port)
        try:
            c2.send({"type": "reset", "tick": 5})
            u2 = c2.recv()
            u1 = c1.recv()
            self.assertEqual(u2, {"type": "book_update", "seq": 0, "bids": [], "asks": [], "last_trade": None})
            self.assertEqual(u1, u2)

            # ME-01 / ME-05: c1 posts sell 10 @ 10020
            c1.send({"type": "new_order", "client_id": "s1", "side": "sell", "price": 10020, "qty": 10})
            ack1 = c1.recv()
            self.assertEqual(ack1["type"], "ack")
            self.assertEqual(ack1["for"], "new_order")
            self.assertEqual(ack1["status"], "accepted")
            oid_s1 = ack1["order_id"]
            self.assertIsInstance(oid_s1, int)
            upd = c1.recv()
            self.assertEqual(upd["seq"], 1)
            self.assertEqual(upd["asks"], [[10020, 10]])
            self.assertEqual(c2.recv(), upd)

            # ME-12: off_tick rejected AND consumes client_id (ME-26)
            c2.send({"type": "new_order", "client_id": "bad1", "side": "buy", "price": 10022, "qty": 5})
            rej = c2.recv()
            self.assertEqual(rej, {"type": "ack", "for": "new_order", "client_id": "bad1", "status": "rejected", "reason": "off_tick"})
            self.assertEqual(c2.recv()["seq"], 2)
            self.assertEqual(c1.recv()["seq"], 2)

            c2.send({"type": "new_order", "client_id": "bad1", "side": "buy", "price": 10020, "qty": 5})
            dup = c2.recv()
            self.assertEqual(dup["reason"], "duplicate_client_id")
            self.assertEqual(c2.recv()["seq"], 3)
            self.assertEqual(c1.recv()["seq"], 3)

            # Partial cross: c2 buys 4 @ 10025 -> fills at resting 10020, incoming fill before resting fill
            c2.send({"type": "new_order", "client_id": "b1", "side": "buy", "price": 10025, "qty": 4})
            b_ack = c2.recv()
            self.assertEqual(b_ack["status"], "accepted")
            b_fill = c2.recv()
            s_fill = c1.recv()
            self.assertEqual(b_fill["type"], "fill")
            self.assertEqual(s_fill["type"], "fill")
            self.assertEqual(b_fill["trade_id"], s_fill["trade_id"])
            self.assertEqual(b_fill["price"], 10020)
            self.assertEqual(b_fill["qty"], 4)
            self.assertEqual(b_fill["remaining"], 0)
            self.assertEqual(s_fill["remaining"], 6)
            upd = c2.recv()
            self.assertEqual(upd["asks"], [[10020, 6]])
            self.assertEqual(upd["last_trade"], 10020)
            self.assertEqual(c1.recv(), upd)

            # ME-10: c2 cannot cancel c1's order -> not_owner
            c2.send({"type": "cancel", "order_id": oid_s1})
            self.assertEqual(c2.recv()["reason"], "not_owner")
            self.assertEqual(c2.recv()["type"], "book_update")
            self.assertEqual(c1.recv()["type"], "book_update")

            # ME-07 / ME-09: c1 cancels remaining 6, second cancel gets already_cancelled
            c1.send({"type": "cancel", "order_id": oid_s1})
            c_ack = c1.recv()
            self.assertEqual(c_ack, {"type": "ack", "for": "cancel", "order_id": oid_s1, "status": "cancelled", "remaining": 6})
            self.assertEqual(c1.recv()["asks"], [])
            self.assertEqual(c2.recv()["asks"], [])

            c1.send({"type": "cancel", "order_id": oid_s1})
            self.assertEqual(c1.recv()["reason"], "already_cancelled")
            self.assertEqual(c1.recv()["type"], "book_update")
            self.assertEqual(c2.recv()["type"], "book_update")

            # ME-13: market order on empty book -> ack, cancelled(market_unfilled), book_update
            c1.send({"type": "new_order", "client_id": "m1", "side": "buy", "qty": 3, "order_type": "market"})
            m_ack = c1.recv()
            self.assertEqual(m_ack["status"], "accepted")
            m_can = c1.recv()
            self.assertEqual(m_can, {"type": "cancelled", "order_id": m_ack["order_id"], "remaining": 3, "reason": "market_unfilled"})
            self.assertEqual(c1.recv()["type"], "book_update")
            self.assertEqual(c2.recv()["type"], "book_update")

            # ME-27: malformed line -> error + book_update, server stays up
            c1.send_raw(b"{not-json}\n")
            self.assertEqual(c1.recv(), {"type": "error", "reason": "malformed"})
            self.assertEqual(c1.recv()["type"], "book_update")
            self.assertEqual(c2.recv()["type"], "book_update")

            # ME-29: reset without tick keeps tick=5
            c1.send({"type": "reset"})
            self.assertEqual(c1.recv()["seq"], 0)
            self.assertEqual(c2.recv()["seq"], 0)
            c1.send({"type": "new_order", "client_id": "tcheck", "side": "buy", "price": 10002, "qty": 1})
            self.assertEqual(c1.recv()["reason"], "off_tick")
            self.assertEqual(c1.recv()["seq"], 1)
            self.assertEqual(c2.recv()["seq"], 1)
        finally:
            c1.close()
            c2.close()

    def test_market_maker_bot_simulator_protocol(self):
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        port = srv.getsockname()[1]

        bot = MarketMakerBot()
        t = threading.Thread(target=bot.run, args=("127.0.0.1", port), daemon=True)
        t.start()

        conn, _ = srv.accept()
        try:
            conn.settimeout(2.0)
            reader = conn.makefile("r", encoding="utf-8")

            def send(obj: dict) -> None:
                conn.sendall((json.dumps(obj, separators=(",", ":")) + "\n").encode("utf-8"))

            send({"type": "session_start", "session": "s1", "tick": 5, "steps": 2, "step_ms": 100, "max_inventory": 100, "max_msgs_per_step": 5})
            send({"type": "book_update", "seq": 1, "bids": [[9995, 10]], "asks": [[10005, 10]], "last_trade": 10000})
            send({"type": "step", "n": 1, "t_ms": 100, "inventory": 0, "cash": 0})

            msgs = []
            while True:
                m = json.loads(reader.readline())
                msgs.append(m)
                if m["type"] == "end_step":
                    break
            self.assertEqual(msgs[-1], {"type": "end_step", "n": 1})
            orders = [m for m in msgs if m["type"] == "new_order"]
            self.assertEqual(len(orders), 2)
            for o in orders:
                self.assertEqual(o["price"] % 5, 0)
            self.assertLessEqual(len(msgs) - 1, 5)

            send({"type": "session_end", "pnl": 0, "inventory": 0, "penalty": 0})
            reader.close()
        finally:
            conn.close()
            srv.close()
            t.join(timeout=2.0)

    def test_me28_max_line_and_client_id(self):
        c1 = _LineClient("127.0.0.1", self.port)
        try:
            c1.send({"type": "reset", "tick": 5})
            self.assertEqual(c1.recv()["seq"], 0)

            # 32-char client_id padded to EXACTLY 4,096 bytes including '\n'
            cid32 = "a" * 32
            base = json.dumps(
                {"type": "new_order", "client_id": cid32, "side": "buy", "price": 10000, "qty": 1},
                separators=(",", ":"),
            ).encode("utf-8")
            padded_4096 = base + (b" " * (4096 - len(base) - 1)) + b"\n"
            self.assertEqual(len(padded_4096), 4096)
            c1.send_raw(padded_4096)
            ack = c1.recv()
            self.assertEqual(ack["status"], "accepted")
            self.assertEqual(ack["client_id"], cid32)
            self.assertEqual(c1.recv()["seq"], 1)

            # 33-char client_id -> malformed + book_update
            cid33 = "b" * 33
            c1.send({"type": "new_order", "client_id": cid33, "side": "buy", "price": 10000, "qty": 1})
            self.assertEqual(c1.recv(), {"type": "error", "reason": "malformed"})
            self.assertEqual(c1.recv()["seq"], 2)

            # Oversized multi-chunk line (> 8,000 bytes, no early error) -> EXACTLY ONE malformed + book_update
            c1.send_raw(b"x" * 4500)
            c1.send_raw(b"y" * 4500 + b"\n")
            self.assertEqual(c1.recv(), {"type": "error", "reason": "malformed"})
            self.assertEqual(c1.recv()["seq"], 3)

            # Next valid order still succeeds with seq=4
            c1.send({"type": "new_order", "client_id": "ok-after-big", "side": "sell", "price": 10005, "qty": 1})
            self.assertEqual(c1.recv()["status"], "accepted")
            self.assertEqual(c1.recv()["seq"], 4)
        finally:
            c1.close()


if __name__ == "__main__":
    unittest.main()
