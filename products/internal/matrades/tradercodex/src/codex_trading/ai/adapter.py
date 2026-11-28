import hashlib
import hmac
import json
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Any

from pydantic import SecretStr

from codex_trading.ai.models import MARKET_TOOLS, TOOLS, BridgeConfig, ReadArguments
from codex_trading.ai.snapshot import load


class ReadOnlyTradingAdapter:
    def __init__(
        self,
        config: BridgeConfig,
        token: SecretStr,
        signing_key: SecretStr,
        clock: Callable[[], datetime],
    ) -> None:
        self.config, self.signing_key, self.clock = config, signing_key, clock
        hashed = hashlib.sha256(token.get_secret_value().encode()).hexdigest()
        matched = [p for p in config.principals if hmac.compare_digest(p.token_sha256, hashed)]
        if len(matched) != 1 or len(token.get_secret_value()) < 32:
            raise PermissionError("read bridge authentication failed")
        self.principal = matched[0]
        config.audit_path.parent.mkdir(parents=True, exist_ok=True)
        with self.database() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS read_access (
                    id INTEGER PRIMARY KEY, principal TEXT NOT NULL, at TEXT NOT NULL,
                    method_hash TEXT NOT NULL, arguments_hash TEXT NOT NULL, status TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS read_rate (
                    principal TEXT NOT NULL, minute INTEGER NOT NULL, count INTEGER NOT NULL,
                    PRIMARY KEY(principal,minute));
            """)

    @contextmanager
    def database(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.config.audit_path, timeout=5, isolation_level=None)
        try:
            app = db.execute("PRAGMA application_id").fetchone()[0]
            tables = db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
            if app not in (0, 1129595192) or (not app and tables):
                raise ValueError("not a read audit database")
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=FULL")
            db.execute("PRAGMA application_id=1129595192")
            db.execute("BEGIN IMMEDIATE")
            yield db
            if db.in_transaction:
                db.commit()
        except BaseException:
            if db.in_transaction:
                db.rollback()
            raise
        finally:
            db.close()

    def tool_names(self) -> tuple[str, ...]:
        return tuple(t for t in TOOLS if t in self.principal.tools)

    def call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        now = self.clock()
        status = "UNAVAILABLE"
        response: dict[str, Any] = {
            "status": "UNAVAILABLE",
            "reason": "INPUT_UNAVAILABLE",
            "requested_at": now.isoformat(),
            "data": None,
        }
        with self.database() as db:
            minute = int(now.timestamp()) // 60
            row = db.execute(
                "SELECT count FROM read_rate WHERE principal=? AND minute=?",
                (self.principal.principal_id, minute),
            ).fetchone()
            count = row[0] if row else 0
            db.execute(
                "INSERT OR REPLACE INTO read_rate VALUES(?,?,?)",
                (self.principal.principal_id, minute, count + 1),
            )
            if count >= self.config.requests_per_minute:
                response["reason"] = "RATE_LIMITED"
            elif name not in self.tool_names():
                response["reason"] = "TOOL_NOT_PERMITTED"
            else:
                try:
                    args = ReadArguments.model_validate(arguments)
                    if (
                        (name in MARKET_TOOLS and args.symbol is None)
                        or (name not in MARKET_TOOLS and args.symbol is not None)
                        or (name != "get_market_data" and args.timeframe is not None)
                    ):
                        raise ValueError("invalid tool scope")
                    snapshot = load(
                        self.config.snapshot_path, self.signing_key, self.config.max_snapshot_bytes
                    )
                    if not snapshot.generated_at <= now < snapshot.valid_until:
                        response["reason"] = "SNAPSHOT_STALE_OR_FUTURE"
                    else:
                        datum = next(
                            (
                                d
                                for d in snapshot.datasets
                                if d.tool == name
                                and d.symbol == args.symbol
                                and d.timeframe == args.timeframe
                            ),
                            None,
                        )
                        if datum is None:
                            response["reason"] = "DATASET_MISSING"
                        elif not datum.as_of <= now < datum.valid_until:
                            response["reason"] = "DATASET_STALE_OR_FUTURE"
                        else:
                            data = {
                                k: v[-args.limit :] if isinstance(v, list) else v
                                for k, v in datum.data.items()
                            }
                            response = {
                                "status": "AVAILABLE",
                                "as_of": datum.as_of.isoformat(),
                                "valid_until": min(
                                    datum.valid_until, snapshot.valid_until
                                ).isoformat(),
                                "snapshot_at": snapshot.generated_at.isoformat(),
                                "provenance": datum.provenance,
                                "issues": datum.issues,
                                "data": data,
                                "execution_permission": False,
                            }
                            status = "AVAILABLE"
                except Exception:
                    response["reason"] = "INVALID_INPUT_OR_UNTRUSTED_DATA"
            if len(json.dumps(response, allow_nan=False)) > 512_000:
                response = {"status": "UNAVAILABLE", "reason": "RESPONSE_TOO_LARGE", "data": None}
                status = "UNAVAILABLE"
            db.execute(
                "INSERT INTO read_access(principal,at,method_hash,arguments_hash,status) "
                "VALUES(?,?,?,?,?)",
                (
                    self.principal.principal_id,
                    now.isoformat(),
                    hashlib.sha256(name.encode()).hexdigest(),
                    hashlib.sha256(json.dumps(arguments, sort_keys=True).encode()).hexdigest(),
                    status,
                ),
            )
        # No result is released before its access audit commits.
        return response
