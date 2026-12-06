# Installing `kind-mcp` (Agent-Native Guide)

This guide is written for both humans and AI agents. Zero packages or `pip install` steps are required.

## Prerequisites

1. Verify Python 3.8+ is available:
   ```sh
   python3 --version
   ```
2. Verify the server runs and lists its 10 tools:
   ```sh
   python3 kind-mcp/server.py --list-tools
   ```
3. Verify live read-only connectivity:
   ```sh
   python3 kind-mcp/server.py --call kindelia_info '{}'
   ```

## Plug-and-Play MCP Client Configuration

Use the same JSON snippet in Claude Desktop, Claude Code, Cursor, Windsurf, or any stdio MCP host (replace `/ABS/PATH/TO/kind-mcp/server.py` with your local path):

```json
{
  "mcpServers": {
    "kindelia": {
      "command": "python3",
      "args": ["/ABS/PATH/TO/kind-mcp/server.py"],
      "env": {
        "KINDELIA_RPC": "https://api.kiscan.xyz",
        "KINDELIA_POOL": "https://kindeliapool.com",
        "KINDELIA_WIKI": "https://kindelia.wiki"
      }
    }
  }
}
```

To point at your own local node instead of the public API, pass `--rpc http://127.0.0.1:8420` (or `http://127.0.0.1:8426/api` if running `kindeliascan/server.py`).

## Verification Oracle

Run the local test suite (checks JSON-RPC `initialize`, `tools/list`, fail-closed input validation, and live read-only queries):

```sh
python3 kind-mcp/test_mcp.py
```
