#!/usr/bin/env python3
"""kind-mcp: zero-dependency, read-only MCP server and CLI for Kindelia.

Respects SPEC.md §1.11 (userspace tooling above consensus) and SPEC.md §4, §7
(strictly read-only; never touches wallet.key or signs WOTS transactions).

Works with any MCP client over stdio (JSON-RPC 2.0, newline or Content-Length
framed) and directly as a CLI via `--call <tool> '<json>'`.
Python 3.8+ standard library only.
"""

import argparse
import json
import os
import re
import struct
import sys
import urllib.error
import urllib.request

HEX64_RE = re.compile(r"^[0-9a-fA-F]{64}$")
UINT_RE = re.compile(r"^[0-9]{1,18}$")
SEND_RE = re.compile(
    r"(?:\+\+-|Send)\(\s*\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)\s*,\s*(\d+)"
)
SERVER_INFO = {"name": "kind-mcp", "version": "0.1.0"}
PROTO_VERSION = "2024-11-05"


def decode_sends(body: str) -> list:
    if not body:
        return []
    out = []
    for m in SEND_RE.finditer(body):
        w0, w1, w2, w3, amt = (int(m.group(i)) for i in range(1, 6))
        if max(w0, w1, w2, w3) <= 0xFFFFFFFFFFFFFFFF and amt > 0:
            addr = struct.pack("<4Q", w0, w1, w2, w3).hex()
            if addr != "0" * 64:
                out.append({"recipient": addr, "amount_units": amt, "amount_ki": amt / 1_000_000})
    return out


def fetch_json(url: str, timeout: float = 8.0):
    req = urllib.request.Request(url, headers={"User-Agent": "kind-mcp/0.1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", errors="replace")[:300]
        raise ValueError(f"HTTP {e.code} from {url}: {raw}")
    except urllib.error.URLError as e:
        raise ValueError(f"Unreachable endpoint {url}: {e.reason}")


def req_hex64(args: dict, key: str) -> str:
    val = str(args.get(key, "")).strip().lower()
    if not HEX64_RE.match(val):
        raise ValueError(f"'{key}' must be exactly 64 hex characters")
    return val


def req_uint(args: dict, key: str, default: int = 0) -> int:
    if key not in args or args[key] is None:
        return default
    raw = str(args[key]).strip()
    if not UINT_RE.match(raw):
        raise ValueError(f"'{key}' must be a non-negative integer")
    return int(raw)


TOOLS = [
    {
        "name": "kindelia_info",
        "description": "Read Kindelia chain tip height, network START:LEVEL, difficulty, mempool count, Book size, and peers.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "kindelia_block",
        "description": "Read a Kindelia block header and transactions by non-negative height or 64-hex block hash.",
        "inputSchema": {
            "type": "object",
            "properties": {"id": {"type": "string", "description": "Block height (e.g. '316') or 64-hex hash"}},
            "required": ["id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "kindelia_tx",
        "description": "Read a Kindelia transaction by 64-hex hash (including historical txs past KEEP) with decoded Send transfers.",
        "inputSchema": {
            "type": "object",
            "properties": {"hash": {"type": "string", "description": "64-hex transaction hash"}},
            "required": ["hash"],
            "additionalProperties": False,
        },
    },
    {
        "name": "kindelia_entry",
        "description": "Read an account balance and current WOTS key, or a contract's main Book index and cell count.",
        "inputSchema": {
            "type": "object",
            "properties": {"address": {"type": "string", "description": "64-hex Kindelia account or contract address"}},
            "required": ["address"],
            "additionalProperties": False,
        },
    },
    {
        "name": "kindelia_history",
        "description": "Read indexed received Send transfers, sent transactions, and mined blocks for a 64-hex address.",
        "inputSchema": {
            "type": "object",
            "properties": {"address": {"type": "string", "description": "64-hex Kindelia address"}},
            "required": ["address"],
            "additionalProperties": False,
        },
    },
    {
        "name": "kindelia_book",
        "description": "Read immutable NanoBend Book definitions starting at a numeric index.",
        "inputSchema": {
            "type": "object",
            "properties": {"from": {"type": "integer", "minimum": 0, "default": 0}},
            "additionalProperties": False,
        },
    },
    {
        "name": "kindelia_mempool",
        "description": "Read waiting transactions in the Kindelia mempool.",
        "inputSchema": {
            "type": "object",
            "properties": {"from": {"type": "integer", "minimum": 0, "default": 0}},
            "additionalProperties": False,
        },
    },
    {
        "name": "kindelia_pool_stats",
        "description": "Read live Kind Pool statistics (hashrate, workers, fee, maturity, payout status, paid/unpaid totals).",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "kindelia_pool_miner",
        "description": "Read a miner's Kind Pool balance, paid units, share count, and active workers by 64-hex payout address.",
        "inputSchema": {
            "type": "object",
            "properties": {"address": {"type": "string", "description": "64-hex miner payout address"}},
            "required": ["address"],
            "additionalProperties": False,
        },
    },
    {
        "name": "kindelia_vectors",
        "description": "Read machine-generated SPEC.md §2, §4, §9 conformance vectors (SHA3-256 PoW, diff_at, emission cap, WOTS sum).",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
]


def call_tool(name: str, args: dict, cfg: dict):
    args = args or {}
    rpc = cfg["rpc"].rstrip("/")
    pool = cfg["pool"].rstrip("/")
    wiki = cfg["wiki"].rstrip("/")

    if name == "kindelia_info":
        return fetch_json(f"{rpc}/info")
    if name == "kindelia_block":
        bid = str(args.get("id", "")).strip().lower()
        if not (UINT_RE.match(bid) or HEX64_RE.match(bid)):
            raise ValueError("'id' must be a non-negative integer height or 64-hex block hash")
        return fetch_json(f"{rpc}/block/{bid}")
    if name == "kindelia_tx":
        txh = req_hex64(args, "hash")
        tx = fetch_json(f"{rpc}/tx/{txh}")
        if isinstance(tx, dict) and tx.get("body"):
            tx = dict(tx)
            tx["decoded_sends"] = decode_sends(tx["body"])
        return tx
    if name == "kindelia_entry":
        addr = req_hex64(args, "address")
        return fetch_json(f"{rpc}/entry/{addr}")
    if name == "kindelia_history":
        addr = req_hex64(args, "address")
        return fetch_json(f"{rpc}/history/{addr}")
    if name == "kindelia_book":
        start = req_uint(args, "from", 0)
        return fetch_json(f"{rpc}/book?from={start}")
    if name == "kindelia_mempool":
        start = req_uint(args, "from", 0)
        return fetch_json(f"{rpc}/pool?from={start}")
    if name == "kindelia_pool_stats":
        return fetch_json(f"{pool}/api/stats")
    if name == "kindelia_pool_miner":
        addr = req_hex64(args, "address")
        return fetch_json(f"{pool}/api/miner/{addr}")
    if name == "kindelia_vectors":
        return fetch_json(f"{wiki}/vectors.json")
    raise ValueError(f"Unknown tool: {name}")


def handle_rpc(msg: dict, cfg: dict):
    mid = msg.get("id")
    method = msg.get("method", "")
    params = msg.get("params") or {}

    if method == "notifications/initialized":
        return None
    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": mid,
            "result": {
                "protocolVersion": PROTO_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": mid, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": TOOLS}}
    if method == "tools/call":
        tname = params.get("name", "")
        targs = params.get("arguments") or {}
        try:
            data = call_tool(tname, targs, cfg)
            return {
                "jsonrpc": "2.0",
                "id": mid,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(data, indent=2)}],
                    "isError": False,
                },
            }
        except Exception as e:
            return {
                "jsonrpc": "2.0",
                "id": mid,
                "result": {
                    "content": [{"type": "text", "text": f"error: {e}"}],
                    "isError": True,
                },
            }
    if mid is None:
        return None
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"Method not found: {method}"}}


def read_message(stdin_buf):
    """Reads either Content-Length framed or newline-delimited JSON-RPC messages."""
    while True:
        line = stdin_buf.readline()
        if not line:
            return None, "line"
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith(b"{"):
            return json.loads(stripped.decode("utf-8")), "line"
        if stripped.lower().startswith(b"content-length:"):
            length = int(stripped.split(b":", 1)[1].strip())
            while True:
                hdr = stdin_buf.readline()
                if not hdr or hdr in (b"\r\n", b"\n"):
                    break
            body = stdin_buf.read(length)
            if not body:
                return None, "framed"
            return json.loads(body.decode("utf-8")), "framed"


def write_message(stdout_buf, obj: dict, mode: str):
    raw = json.dumps(obj, separators=(",", ":")).encode("utf-8")
    if mode == "framed":
        stdout_buf.write(f"Content-Length: {len(raw)}\r\n\r\n".encode("ascii") + raw)
    else:
        stdout_buf.write(raw + b"\n")
    stdout_buf.flush()


def main():
    p = argparse.ArgumentParser(description="Zero-dependency read-only Kindelia MCP server and CLI")
    p.add_argument("--rpc", default=os.environ.get("KINDELIA_RPC", "https://api.kiscan.xyz"), help="Kindelia read-only JSON API base URL")
    p.add_argument("--pool", default=os.environ.get("KINDELIA_POOL", "https://kindeliapool.com"), help="Kind Pool HTTP base URL")
    p.add_argument("--wiki", default=os.environ.get("KINDELIA_WIKI", "https://kindelia.wiki"), help="Kindelia Wiki base URL")
    p.add_argument("--list-tools", action="store_true", help="Print available MCP tools as JSON and exit")
    p.add_argument("--call", nargs=2, metavar=("TOOL", "JSON_ARGS"), help="Invoke one tool from CLI and exit")
    args = p.parse_args()

    cfg = {"rpc": args.rpc, "pool": args.pool, "wiki": args.wiki}

    if args.list_tools:
        print(json.dumps(TOOLS, indent=2))
        return 0
    if args.call:
        try:
            parsed = json.loads(args.call[1])
            print(json.dumps(call_tool(args.call[0], parsed, cfg), indent=2))
            return 0
        except Exception as e:
            print(f"error: {e}", file=sys.stderr)
            return 1

    stdin_buf = sys.stdin.buffer
    stdout_buf = sys.stdout.buffer
    while True:
        msg, mode = read_message(stdin_buf)
        if msg is None:
            break
        resp = handle_rpc(msg, cfg)
        if resp is not None:
            write_message(stdout_buf, resp, mode)
    return 0


if __name__ == "__main__":
    sys.exit(main())
