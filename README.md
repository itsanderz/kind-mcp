# kind-mcp

Zero-dependency, read-only MCP server, CLI, and portable agent skill for Kindelia (`SPEC.md §1.11`).

## Limitations

- **Strictly read-only:** Refuses signing, key generation, `/work`, and `/submit` to preserve WOTS one-time key safety (`SPEC.md §4, §7`). Use `ki-wallet` or `kindelia send` locally for signing.
- **Testnet default:** Public defaults (`https://api.kiscan.xyz`, `https://kindeliapool.com`) point to the pre-mainnet testnet until official mainnet genesis constants launch.
- **No external dependencies:** Pure Python 3.8+ stdlib. Works over both newline-delimited and `Content-Length` framed JSON-RPC 2.0 stdio.

## Usage

- **MCP stdio server:** `python3 kind-mcp/server.py`
- **Direct CLI call:** `python3 kind-mcp/server.py --call kindelia_info '{}'`
- **Agent installation:** Read [install.md](install.md) and [SKILL.md](SKILL.md).

## Verification

```sh
python3 kind-mcp/test_mcp.py
```
