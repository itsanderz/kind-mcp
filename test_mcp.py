#!/usr/bin/env python3
"""Zero-dependency test suite for kind-mcp (JSON-RPC stdio, CLI, and fail-closed validation)."""

import json
import os
import subprocess
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, "server.py")


class MockHandler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        return

    def do_GET(self):
        routes = {
            "/info": {"start": 1796532028, "level": 21, "blocks": 317, "book": 3, "pool": 0, "peers": 0},
            "/block/316": {"height": 316, "hash": "aa" * 32, "txns": []},
            "/tx/" + "bb" * 32: {
                "hash": "bb" * 32, "from": "cc" * 32, "fees": 1000,
                "body": "++-((1229782938247303441, 1229782938247303441, 1229782938247303441, 1229782938247303441), 5000000, -$)",
            },
            "/entry/" + "11" * 32: {"addr": "11" * 32, "coin": 5000000, "kind": "account", "key": "11" * 32},
            "/history/" + "11" * 32: {"addr": "11" * 32, "txs": [], "received": [{"hash": "bb" * 32, "amount": 5000000}], "mined_blocks": []},
            "/book?from=0": [{"from": 0, "size": 3, "names": ["Hash", "Data", "Actn"]}],
            "/pool?from=0": [],
            "/api/stats": {"pool_name": "Kind Pool", "node_online": True, "height": 317},
            "/api/miner/" + "11" * 32: {"miner": {"addr": "11" * 32, "paid_units": 5000000}},
            "/vectors.json": {"total_supply_units": 1342176743129088, "wots_constant_sum": 4080},
            "/quorum": {"total": 3, "online": 3, "agreed": 3, "consensus": True, "nodes": []},
            "/entry/" + "22" * 32: {"addr": "22" * 32, "coin": 1000000, "kind": "contract"},
            "/history/" + "22" * 32: {"addr": "22" * 32, "txs": [], "received": [], "calls": [{"hash": "dd" * 32, "amount": 0}], "mined_blocks": []},
            "/tx/" + "dd" * 32: {
                "hash": "dd" * 32, "from": "cc" * 32, "fees": 1000, "why": "",
                "body": "+(0x1, +(0x0101010101010101, +(0x0202020202020202, +(0x0303030303030303, +(0x0404040404040404, -$)))))",
            },
        }
        if self.path in routes:
            body = json.dumps(routes[self.path]).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()


class TestKindMcp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), MockHandler)
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def test_stdio_jsonrpc_and_fail_closed_inputs(self):
        proc = subprocess.Popen(
            [sys.executable, SERVER, "--rpc", self.base, "--pool", self.base, "--wiki", self.base],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        try:
            reqs = [
                {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
                {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "kindelia_tx", "arguments": {"hash": "bb" * 32}}},
                {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "kindelia_entry", "arguments": {"address": "not-hex"}}},
                {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "kindelia_block", "arguments": {"id": "../work"}}},
                {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "kindelia_vectors", "arguments": {}}},
                {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "kindelia_quorum", "arguments": {}}},
                {"jsonrpc": "2.0", "id": 8, "method": "tools/call", "params": {"name": "kindelia_swap_watch", "arguments": {"contract": "22" * 32}}},
                {"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": {"name": "kindelia_swap_verify", "arguments": {"kindelia_tip": 100, "kindelia_deadline": 5000, "evm_now": 1000, "evm_deadline": 2000}}},
                {"jsonrpc": "2.0", "id": 10, "method": "tools/call", "params": {"name": "kindelia_swap_verify", "arguments": {"kindelia_tip": 100, "kindelia_deadline": 5000, "evm_now": 1000, "evm_deadline": 2000, "min_margin_sec": 0}}},
            ]
            payload = "".join(json.dumps(r) + "\n" for r in reqs).encode("utf-8")
            out, err = proc.communicate(payload, timeout=5)
            self.assertEqual(proc.returncode, 0, err.decode("utf-8", errors="replace"))
            resps = [json.loads(line) for line in out.decode("utf-8").splitlines() if line.strip()]
            self.assertEqual(len(resps), 10)
            # 1: initialize
            self.assertEqual(resps[0]["result"]["serverInfo"]["name"], "kind-mcp")
            # 2: tools/list has all 13 tools
            self.assertEqual(len(resps[1]["result"]["tools"]), 13)
            # 3: tx decodes NanoBend Send tuple cleanly
            tx_data = json.loads(resps[2]["result"]["content"][0]["text"])
            self.assertEqual(tx_data["decoded_sends"][0]["recipient"], "11" * 32)
            self.assertEqual(tx_data["decoded_sends"][0]["amount_units"], 5000000)
            # 4 & 5: malformed inputs fail closed with isError=True
            self.assertTrue(resps[3]["result"]["isError"])
            self.assertTrue(resps[4]["result"]["isError"])
            # 6: vectors
            vec = json.loads(resps[5]["result"]["content"][0]["text"])
            self.assertEqual(vec["total_supply_units"], 1342176743129088)
            # 7: quorum
            q = json.loads(resps[6]["result"]["content"][0]["text"])
            self.assertTrue(q["consensus"])
            # 8: swap_watch extracts hex preimage from zero-value call
            sw = json.loads(resps[7]["result"]["content"][0]["text"])
            self.assertIsNotNone(sw["revealed_preimage"])
            self.assertEqual(sw["revealed_preimage"]["tx_hash"], "dd" * 32)
            # 9: swap_verify passes safe margin; 10: rejects margin < 1800s
            sv = json.loads(resps[8]["result"]["content"][0]["text"])
            self.assertTrue(sv["safe"])
            self.assertTrue(resps[9]["result"]["isError"])
        finally:
            if proc.poll() is None:
                proc.kill()

    def test_cli_call_and_framed_stdio(self):
        res = subprocess.run(
            [sys.executable, SERVER, "--rpc", self.base, "--call", "kindelia_info", "{}"],
            capture_output=True, text=True, timeout=5,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(json.loads(res.stdout)["blocks"], 317)

        # Verify Content-Length framing support
        msg = json.dumps({"jsonrpc": "2.0", "id": 9, "method": "ping"}).encode("utf-8")
        framed = f"Content-Length: {len(msg)}\r\n\r\n".encode("ascii") + msg
        proc = subprocess.Popen(
            [sys.executable, SERVER, "--rpc", self.base],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        out, _ = proc.communicate(framed, timeout=5)
        self.assertIn(b"Content-Length:", out)
        self.assertIn(b'"id":9', out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
