import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

from codex_trading.operations.backup import backup, restore, retain, verify
from codex_trading.operations.monitoring import OperationsStore


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Local read diagnostics and fail-closed data recovery"
    )
    subs = parser.add_subparsers(dest="command", required=True)
    health = subs.add_parser("health")
    health.add_argument("--state-root", type=Path, default=Path("var"))
    save = subs.add_parser("backup")
    save.add_argument("--state-root", type=Path, default=Path("var"))
    save.add_argument("--destination", type=Path, required=True)
    check = subs.add_parser("verify-backup")
    check.add_argument("directory", type=Path)
    recovery = subs.add_parser("restore")
    recovery.add_argument("directory", type=Path)
    recovery.add_argument("--destination", type=Path, required=True)
    retention = subs.add_parser("retain")
    retention.add_argument("--destination", type=Path, required=True)
    retention.add_argument("--days", type=int, default=30)
    args = parser.parse_args()
    now = datetime.now(UTC)
    try:
        if args.command == "health":
            items = OperationsStore(args.state_root / "operations.sqlite3").observations(now)
            print(
                json.dumps(
                    {
                        "observations": [r.model_dump(mode="json") for r in items],
                        "ready": bool(items) and all(r.status == "OK" for r in items),
                    }
                )
            )
        elif args.command == "backup":
            print(json.dumps({"backup": str(backup(args.state_root, args.destination, now))}))
        elif args.command == "verify-backup":
            print(json.dumps({"verified_files": len(verify(args.directory))}))
        elif args.command == "restore":
            restore(args.directory, args.destination)
            print('{"restored":true,"emergency_disabled":true}')
        else:
            print(json.dumps({"removed": retain(args.destination, now, args.days)}))
        return 0
    except Exception:
        print('{"error":"OPERATIONS_FAILED"}')
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
