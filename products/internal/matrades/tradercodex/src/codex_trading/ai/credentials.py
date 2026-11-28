"""Create an operator-owned read ACL using existing protected environment secrets."""

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

from codex_trading.ai.models import MARKET_TOOLS, TOOLS, BridgeConfig, Principal


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Read bridge ACL setup; never prints secret values"
    )
    parser.add_argument("--output", type=Path, default=Path("var/read-bridge.json"))
    parser.add_argument("--snapshot", type=Path, default=Path("var/ai-inbox/snapshot.json"))
    parser.add_argument("--principal", default="codex-research")
    parser.add_argument("--scope", choices=["market", "portfolio", "all"], default="market")
    parser.add_argument("--mcp-example", action="store_true")
    args = parser.parse_args()
    try:
        if args.mcp_example:
            print("[mcp_servers.codex_trading]")
            print("command = " + json.dumps(sys.executable))
            print(
                "args = "
                + json.dumps(
                    ["-m", "codex_trading.ai.server", "--config", str(args.output.resolve())]
                )
            )
            print("cwd = " + json.dumps(str(Path.cwd())))
            print('env_vars = ["CODEX_READ_TOKEN", "CODEX_READ_SIGNING_KEY"]')
            print("enabled_tools = " + json.dumps(list(TOOLS)))
            return 0
        token, key = os.environ["CODEX_READ_TOKEN"], os.environ["CODEX_READ_SIGNING_KEY"]
        if min(len(token), len(key)) < 32 or token == key:
            raise ValueError("independent random secrets required")
        tools = tuple(
            t
            for t in TOOLS
            if args.scope == "all"
            or (t in MARKET_TOOLS) == (args.scope == "market")
            or t == "get_system_health"
        )
        config = BridgeConfig(
            snapshot_path=args.snapshot.resolve(),
            audit_path=args.output.resolve().parent / "ai-read-audit.sqlite3",
            principals=(
                Principal(
                    principal_id=args.principal,
                    token_sha256=hashlib.sha256(token.encode()).hexdigest(),
                    tools=tools,
                ),
            ),
        )
        args.output.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(args.output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(config.model_dump_json(indent=2))
        print('{"read_acl_created":true,"secrets_written":false}')
        return 0
    except Exception:
        print('{"error":"READ_ACL_CONFIGURATION_FAILED"}')
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
