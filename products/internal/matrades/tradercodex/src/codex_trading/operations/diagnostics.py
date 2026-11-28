"""Local diagnostics and opt-in public-source checks; never connects to MT5."""

import argparse
import json
import re
import socket
import sqlite3
import ssl
from collections.abc import Sequence
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from codex_trading.calendar.collector import CalendarCollector
from codex_trading.calendar.models import CURRENT_URL, CalendarConfig, CalendarFailure
from codex_trading.intelligence.models import MarketOutlook
from codex_trading.models import Symbol, as_utc
from codex_trading.mt5.history import HistoryManifest
from codex_trading.mt5.schemas import Timeframe
from codex_trading.mt5.sessions import ScheduleFile
from codex_trading.news import ENDPOINTS, NewsCollector, NewsConfig
from codex_trading.operations.monitoring import HealthObservation
from codex_trading.public_http import failure_code, public_ssl_context, tls_backend


def code(value: object) -> str:
    return (
        value if isinstance(value, str) and re.fullmatch(r"[A-Z0-9_]{1,120}", value) else "UNKNOWN"
    )


def rows(path: Path, query: str) -> list[tuple[Any, ...]]:
    """Diagnostic reads never initialize a missing database or alter its schema."""
    if not path.is_file():
        return []
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        return db.execute(query).fetchall()


def tls_probe(host: str, timeout: float = 5) -> dict[str, Any]:
    allowed = {urlsplit(url).hostname for url in (*ENDPOINTS.values(), CURRENT_URL)}
    if host not in allowed:
        raise ValueError("public publisher host required")
    try:
        # Use the same verified certificate context as the actual public collectors.
        context = public_ssl_context()
        with (
            socket.create_connection((host, 443), timeout=timeout) as connection,
            context.wrap_socket(connection, server_hostname=host),
        ):
            return {"status": "OK"}
    except Exception as error:
        result: dict[str, Any] = {"status": failure_code(error, "NETWORK_UNAVAILABLE")}
        if isinstance(error, ssl.SSLCertVerificationError):
            verify = getattr(error, "verify_code", None)
            if type(verify) is int:
                result["certificate_verify_code"] = verify
        return result


def history_quality(root: Path, account_ref: str) -> dict[str, Any]:
    """Read only stored quality metadata; never reclassify or rewrite a candle."""
    if not re.fullmatch(r"[a-f0-9]{64}", account_ref):
        raise ValueError("prepared account scope required")
    result = {}
    for symbol in Symbol:
        frames = {}
        for timeframe in (Timeframe.D1, Timeframe.H4, Timeframe.H1, Timeframe.M15, Timeframe.M5):
            path = root / account_ref / symbol.value / timeframe.value / "catalog.sqlite3"
            total = rows(path, "SELECT COUNT(*) FROM chunks")
            # Bound diagnostic work even if the operator has years of chunk generations.
            latest = rows(path, "SELECT payload FROM chunks ORDER BY interval_end DESC LIMIT 500")
            manifests = [HistoryManifest.model_validate_json(row[0]) for row in latest]
            if any(
                m.account_ref != account_ref
                or m.mapping.symbol != symbol
                or m.timeframe != timeframe
                for m in manifests
            ):
                raise ValueError("history catalog scope mismatch")
            frames[timeframe.value] = {
                "catalog_present": path.is_file(),
                "total_chunks": total[0][0] if total else 0,
                "inspected_chunks": len(manifests),
                "inspection_truncated": bool(total and total[0][0] > len(manifests)),
                "rows": sum(m.rows for m in manifests),
                "counts_include_overlapping_chunks": True,
                "completeness_counts": {
                    value: sum(m.completeness.value == value for m in manifests)
                    for value in ("COMPLETE", "INCOMPLETE", "UNKNOWN")
                },
                "issues": sorted(
                    {
                        issue
                        for m in manifests
                        for issue in m.issues
                        if re.fullmatch(r"[a-z_]{1,80}", issue)
                    }
                ),
                "missing_opens": sum(len(m.missing_opens) for m in manifests),
                "policy_generations": len({m.policy_sha256 for m in manifests}),
                "interval_start": min(m.interval_start for m in manifests).isoformat()
                if manifests
                else None,
                "interval_end": max(m.interval_end for m in manifests).isoformat()
                if manifests
                else None,
            }
        result[symbol.value] = frames
    return result


def local_report(
    root: Path, *, now: datetime | None = None, history_root: Path | None = None
) -> dict[str, Any]:
    root = root.resolve(strict=True)
    now = as_utc(now or datetime.now(UTC))
    preparation = json.loads((root / "config/paper-setup.windows.json").read_text(encoding="utf-8"))
    generated = root / "config/paper-generated"
    for field in ("worker_config", "news_config", "calendar_config"):
        if not Path(preparation[field]).resolve().is_relative_to(generated.resolve()):
            raise ValueError("prepared configuration outside its expected directory")
    worker = json.loads(Path(preparation["worker_config"]).read_text(encoding="utf-8"))
    if worker["execution"]["mode"] != "PAPER":
        raise ValueError("diagnostic launcher is PAPER only")
    state = Path(worker["state_root"])
    health = []
    for (payload,) in rows(state / "operations.sqlite3", "SELECT payload FROM health"):
        item = HealthObservation.model_validate_json(payload)
        health.append(
            {
                "component": item.component,
                "status": item.status,
                "reason": item.reason,
                "observed_at": item.observed_at.isoformat(),
                "age_seconds": round((now - item.observed_at).total_seconds(), 2),
                "fresh": item.observed_at <= now < item.valid_until,
            }
        )
    statuses = {
        name: (observed, json.loads(payload))
        for name, observed, payload in rows(
            state / "execution.sqlite3", "SELECT component,observed,payload FROM worker_status"
        )
    }
    contexts = {}
    for symbol in Symbol:
        row = statuses.get("context:" + symbol.value)
        if row:
            context = MarketOutlook.model_validate(row[1])
            contexts[symbol.value] = {
                "as_of": context.as_of.isoformat(),
                "ready": context.ready,
                "no_trade_reasons": list(context.no_trade_reasons),
                "missing_fundamental_categories": [
                    x.value for x in context.fundamentals.missing_categories
                ],
                "frames": {f.timeframe.value: list(f.issues) for f in context.frames},
            }
    failures = {
        name: {"observed_at": row[0], "reason": code(row[1].get("reason"))}
        for name, row in statuses.items()
        if name.startswith(("quote_failure:", "scan_failure:"))
    }
    history_inputs: dict[str, dict[str, Any]] = {}
    for name, (observed, payload) in statuses.items():
        if name.startswith("history_input:"):
            _, symbol_name, timeframe_name = name.split(":")
            symbol = Symbol(symbol_name)
            timeframe = Timeframe(timeframe_name)
            history_inputs.setdefault(symbol.value, {})[timeframe.value] = {
                "observed_at": observed,
                **{
                    key: payload.get(key)
                    for key in (
                        "window_start",
                        "window_end",
                        "candles",
                        "completeness",
                        "issues",
                        "missing_opens",
                        "missing_open_examples",
                    )
                },
            }
    phase = statuses.get("scan_progress")
    progress = None
    if phase:
        progress = {
            "observed_at": phase[0],
            "phase": code(phase[1].get("phase")),
            "symbol": Symbol(phase[1]["symbol"]).value if phase[1].get("symbol") else None,
            "timeframe": Timeframe(phase[1]["timeframe"]).value
            if phase[1].get("timeframe")
            else None,
        }
    calendar_config = CalendarConfig.model_validate_json(
        Path(preparation["calendar_config"]).read_text(encoding="utf-8")
    )
    audits = rows(
        calendar_config.database, "SELECT payload FROM calendar_audit ORDER BY seq DESC LIMIT 20"
    )
    calendar_health = {}
    for (payload,) in audits:
        item = json.loads(payload)
        scope = item.get("scope")
        if scope in {"CURRENT", "HISTORY"} and scope not in calendar_health:
            calendar_health[scope] = {
                key: item.get(key) for key in ("checked_at", "status", "failures")
            }
            calendar_health[scope]["reason"] = code(item.get("reason"))
    news_config = NewsConfig.model_validate_json(
        Path(preparation["news_config"]).read_text(encoding="utf-8")
    )
    schedule_path = Path(preparation["environment"]["CODEX_TRADING_MT5__READ_ONLY__SCHEDULE_FILE"])
    if not schedule_path.resolve().is_relative_to(generated.resolve()):
        raise ValueError("prepared session configuration outside generated directory")
    schedules = ScheduleFile.model_validate_json(schedule_path.read_text(encoding="utf-8"))
    source_health = {}
    for source, stamp, status in rows(
        news_config.database,
        "SELECT source,at,status FROM news_fetches WHERE id IN "
        "(SELECT MAX(id) FROM news_fetches GROUP BY source)",
    ):
        if source in ENDPOINTS:
            source_health[source] = {"checked_at": stamp, "status": code(status)}
    return {
        "kind": "PAPER_DIAGNOSTIC",
        "observed_at_utc": now.isoformat(),
        "broker_contacted": False,
        "broker_orders_enabled": False,
        "credentials_included": False,
        "worker_health": health,
        "scan_progress": progress,
        "last_failures": failures,
        "analysis": contexts,
        "current_history_inputs": history_inputs,
        "history_quality": history_quality(
            history_root or root / "var/market", worker["execution"]["account_ref"]
        ),
        "history_location": "EXPLICIT" if history_root else "DEFAULT_VAR_MARKET",
        "historical_session_evidence": {
            symbol.value: {
                "valid_from": schedule.valid_from.isoformat(),
                "valid_until": schedule.valid_until.isoformat(),
                "quote_hours_verified": schedule.quote_windows is not None,
            }
            for symbol, schedule in schedules.schedules.items()
        },
        "calendar": calendar_health,
        "news": source_health,
        "public_network_used": False,
        "tls_backend": tls_backend(),
    }


def check_sources(root: Path, report: dict[str, Any]) -> None:
    preparation = json.loads((root / "config/paper-setup.windows.json").read_text(encoding="utf-8"))
    news = NewsConfig.model_validate_json(
        Path(preparation["news_config"]).read_text(encoding="utf-8")
    )
    calendar = CalendarConfig.model_validate_json(
        Path(preparation["calendar_config"]).read_text(encoding="utf-8")
    )
    hosts = sorted(
        {str(urlsplit(ENDPOINTS[s.source_id]).hostname) for s in news.sources if s.enabled}
        | {str(urlsplit(CURRENT_URL).hostname)}
    )
    report["public_network_used"] = True
    report["tls"] = {host: tls_probe(host, news.timeout_seconds) for host in hosts}
    # Collection uses the existing immutable observations and persistent pacing. No
    # counters, cooldowns, risk locks or trading configuration are reset here.
    try:
        report["public_collection"] = NewsCollector(news).collect()
    except RuntimeError:
        report["public_collection"] = {"news": "COLLECTOR_BUSY"}
    try:
        snapshot = CalendarCollector(calendar).collect()
        report["public_collection"]["forex_factory"] = "OK"
        report["calendar_current_events"] = len(snapshot.events)
    except CalendarFailure as error:
        report["public_collection"]["forex_factory"] = error.code
    except RuntimeError:
        report["public_collection"]["forex_factory"] = "COLLECTOR_BUSY"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="PAPER diagnostics; never connects to MT5")
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--allow-network", action="store_true")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--history-root", type=Path)
    args = parser.parse_args(argv)
    try:
        root = args.root.resolve(strict=True)
        report = local_report(root, history_root=args.history_root)
        if args.allow_network:
            check_sources(root, report)
        payload = json.dumps(report, indent=2, allow_nan=False)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(payload + "\n", encoding="utf-8")
        print(payload)
        return 0
    except Exception:
        print('{"error":"PAPER_DIAGNOSTIC_FAILED","broker_orders_enabled":false}')
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
