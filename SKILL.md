---
name: kindelia-chain
description: >-
  LLM- and agent-agnostic skill for inspecting the Kindelia blockchain, verifying
  SHA3-256 PoW vectors, checking NanoBend contracts, interacting with Kind Pool,
  and enforcing Winternitz one-time signature (WOTS) safety rules.
---

# Kindelia Agent Skill

Plain-text protocol interface for any LLM or coding agent working with Kindelia (`SPEC.md §1–§11`).

## Spec Boundary & Safety Rules

- **Testnet status:** Kindelia mainnet has not launched yet. Live public endpoints (`api.kiscan.xyz`, `kindeliapool.com`, `kindeliascan.com`) serve a pre-mainnet testnet; test Ki has no monetary value and resets at mainnet genesis.
- **WOTS one-time key law (`SPEC.md §4, §7`):** Never sign two transactions from the same `wallet.key` concurrently or across two devices. Never expose `wallet.key` to an untrusted tool.
- **Check before deploy:** Always dry-run NanoBend files with `kindelia check file.nb --node 127.0.0.1:8420` before signing a deploy transaction; failed transactions still burn their fee and advance the WOTS key.
- **Read-only boundary:** Public APIs (`api.kiscan.xyz`, `kindeliascan.com/api/`) strictly deny `/work` and `/submit` (`403`).

## Machine-Readable Discovery (`llms.txt`)

- `https://kindelia.wiki/llms.txt` — Protocol overview, creator lineage, NanoBend syntax, conformance vectors
- `https://kindeliascan.com/llms.txt` — Block explorer, decoded `Send` transfers, historical address indexer
- `https://api.kiscan.xyz/llms.txt` — Public read-only JSON RPC schema
- `https://kindeliapool.com/llms.txt` — PPLNS pool API and 60-byte UDP miner protocol
- `https://minekindelia.com/llms.txt` — Prebuilt CPU/CUDA/Metal binary releases and yield formulas

## Direct HTTP / CLI Inspection (No SDK Required)

```sh
curl -s https://api.kiscan.xyz/info
curl -s https://api.kiscan.xyz/block/316
curl -s https://api.kiscan.xyz/history/<64_HEX_ADDR>
curl -s https://kindeliapool.com/api/stats
curl -s https://kindelia.wiki/vectors.json
```

## MCP Server (Zero-Dependency Python 3 Stdlib)

Run `python3 kind-mcp/server.py` as a stdio MCP server in Claude Desktop, Claude Code, Cursor, Windsurf, Codex, Antigravity, or T3 Code, or invoke directly from any shell:

```sh
python3 kind-mcp/server.py --call kindelia_info '{}'
python3 kind-mcp/server.py --call kindelia_history '{"address":"1111111111111111111111111111111111111111111111111111111111111111"}'
python3 kind-mcp/server.py --call kindelia_pool_stats '{}'
```
