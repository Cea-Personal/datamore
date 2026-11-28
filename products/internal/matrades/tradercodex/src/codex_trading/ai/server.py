"""Small JSON-RPC MCP stdio server. No network listener, SDK or execution transport."""

import argparse
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TextIO

from pydantic import SecretStr

from codex_trading.ai.adapter import ReadOnlyTradingAdapter
from codex_trading.ai.models import MARKET_TOOLS, BridgeConfig, ReadArguments


class MCPServer:
    def __init__(self, adapter: ReadOnlyTradingAdapter) -> None:
        self.adapter = adapter
        self.initialized = False

    def handle(self, request: dict[str, Any]) -> dict[str, Any] | None:
        identifier = request.get("id")
        if "id" not in request:
            return None
        response: dict[str, Any] = {"jsonrpc": "2.0", "id": identifier}
        try:
            if request.get("jsonrpc") != "2.0" or type(identifier) not in (int, str):
                raise ValueError("invalid request")
            method, params = request.get("method"), request.get("params", {})
            if method == "initialize":
                if self.initialized:
                    raise ValueError("already initialized")
                version = params.get("protocolVersion")
                self.initialized = True
                response["result"] = {
                    "protocolVersion": version
                    if version in {"2024-11-05", "2025-03-26", "2025-06-18"}
                    else "2025-06-18",
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": "codex-trading-readonly", "version": "0.1.0"},
                    "instructions": (
                        "Read-only observations. Missing/stale data means unavailable. "
                        "No execution authority."
                    ),
                }
            elif not self.initialized:
                raise ValueError("initialize first")
            elif method == "ping":
                response["result"] = {}
            elif method == "tools/list":
                tools = []
                for name in self.adapter.tool_names():
                    schema = ReadArguments.model_json_schema()
                    if name in MARKET_TOOLS:
                        schema["required"] = ["symbol"]
                    else:
                        schema["properties"].pop("symbol", None)
                    if name != "get_market_data":
                        schema["properties"].pop("timeframe", None)
                    tools.append(
                        {
                            "name": name,
                            "description": name.replace("_", " ")
                            + " from authenticated timestamped snapshots; never executable",
                            "inputSchema": schema,
                            "annotations": {
                                "readOnlyHint": True,
                                "destructiveHint": False,
                                "idempotentHint": True,
                                "openWorldHint": False,
                            },
                        }
                    )
                response["result"] = {"tools": tools}
            elif method == "tools/call" and set(params) <= {"name", "arguments"}:
                result = self.adapter.call(params["name"], params.get("arguments", {}))
                response["result"] = {
                    "content": [{"type": "text", "text": json.dumps(result, allow_nan=False)}],
                    "isError": result["status"] != "AVAILABLE",
                }
            else:
                response["error"] = {"code": -32601, "message": "Method unavailable"}
        except Exception:
            response["error"] = {
                "code": -32602,
                "message": "Invalid request or unavailable audited read",
            }
        return response

    def serve(self, source: TextIO, output: TextIO) -> None:
        while line := source.readline(32769):
            if len(line.encode("utf-8")) > 32768:
                output.write(
                    '{"jsonrpc":"2.0","id":null,'
                    '"error":{"code":-32700,"message":"Request too large"}}\n'
                )
                output.flush()
                return
            try:
                request = json.loads(line)
                response = (
                    self.handle(request)
                    if isinstance(request, dict)
                    else {
                        "jsonrpc": "2.0",
                        "id": None,
                        "error": {"code": -32600, "message": "Object required"},
                    }
                )
            except Exception:
                response = {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32700, "message": "Invalid JSON"},
                }
            if response:
                output.write(json.dumps(response, allow_nan=False) + "\n")
                output.flush()


def configured_adapter(config_path: Path) -> ReadOnlyTradingAdapter:
    config = BridgeConfig.model_validate_json(config_path.read_text(encoding="utf-8"))
    return ReadOnlyTradingAdapter(
        config,
        SecretStr(os.environ["CODEX_READ_TOKEN"]),
        SecretStr(os.environ["CODEX_READ_SIGNING_KEY"]),
        lambda: datetime.now(UTC),
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Authenticated read-only trading MCP over local stdio"
    )
    parser.add_argument("--config", type=Path, default=Path("config/read-bridge.example.json"))
    args = parser.parse_args()
    try:
        MCPServer(configured_adapter(args.config)).serve(sys.stdin, sys.stdout)
        return 0
    except Exception:
        print(
            "Read-only bridge unavailable; check protected configuration locally.", file=sys.stderr
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
