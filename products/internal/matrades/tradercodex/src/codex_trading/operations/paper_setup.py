"""Prepare account-bound PAPER files from reviewed evidence, without contacting MT5."""

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
from contextlib import ExitStack, closing
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

from pydantic import Field

from codex_trading.assurance.models import AssurancePolicy, CurrentCosts
from codex_trading.calendar.models import CalendarConfig
from codex_trading.config import Settings
from codex_trading.execution.models import ExecutionPolicy
from codex_trading.execution.worker import FRAMES, WorkerConfig
from codex_trading.intelligence.models import IntelligencePolicy
from codex_trading.models import Model, Symbol, Text, UtcTime, as_utc
from codex_trading.mt5.policy import ReadOnlyPolicy
from codex_trading.mt5.schemas import BrokerIdentity, Timeframe, TradingSpecification
from codex_trading.mt5.sessions import ScheduleFile, VerifiedSchedule
from codex_trading.news import NewsConfig
from codex_trading.operations.lock import ProcessLock
from codex_trading.portfolio.models import PortfolioPolicy
from codex_trading.strategies.models import ExecutionCosts
from codex_trading.strategies.registry import StrategyCatalog


class InstrumentEvidence(Model):
    specification: dict[str, Any]
    max_spread_points: float = Field(gt=0)
    reference_price: float = Field(gt=0)
    schedule: dict[str, Any]


class PaperEvidence(Model):
    schema_version: Literal[1]
    mode: Literal["PAPER"]
    broker: Text
    account_currency: Literal["USD"]
    observed_at: UtcTime
    timezone: Text
    time_reference: Text
    bar_anchors: dict[Timeframe, UtcTime]
    commission_per_lot_per_side: Literal[0]
    swap_long_per_lot_day: Literal[0]
    swap_short_per_lot_day: Literal[0]
    slippage_bps_per_side: float = Field(gt=0)
    assumptions: Text
    instruments: dict[Symbol, InstrumentEvidence]


def atomic_json(path: Path, value: dict[str, Any]) -> None:
    descriptor, temporary = tempfile.mkstemp(prefix=".paper-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(value, stream, indent=2, allow_nan=False)
            stream.write("\n")
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def prepare(root: Path, env_file: Path, *, now: datetime | None = None) -> dict[str, Any]:
    """No credentials are copied; only hashes of the configured identity are persisted."""
    root = root.resolve(strict=True)
    now = as_utc(now or datetime.now(UTC))
    settings = Settings(_env_file=env_file)
    if settings.mode.value != "PAPER" or not settings.mt5.login or not settings.mt5.server:
        raise ValueError("existing PAPER environment with expected MT5 identity required")
    login, server = settings.mt5.login.get_secret_value(), settings.mt5.server.get_secret_value()
    if not login.strip() or not server.strip():
        raise ValueError("empty expected MT5 identity")
    account_ref = hashlib.sha256(
        json.dumps([server, str(login)], separators=(",", ":")).encode()
    ).hexdigest()
    server_ref = hashlib.sha256(server.encode()).hexdigest()
    profile = PaperEvidence.model_validate_json(
        (root / "config/broker-octa-paper.json").read_text()
    )
    if set(profile.instruments) != set(Symbol) or set(profile.bar_anchors) != set(FRAMES):
        raise ValueError("complete three-instrument, five-timeframe evidence required")
    if now < profile.observed_at:
        raise ValueError("broker evidence is from the future")
    worker = WorkerConfig.model_validate_json((root / "config/worker.json").read_text())
    risk = PortfolioPolicy.model_validate_json((root / "config/portfolio.json").read_text())
    assurance = AssurancePolicy.model_validate_json((root / "config/assurance.json").read_text())
    for account, broker_server in (
        (worker.execution.account_ref, worker.execution.server_ref),
        (risk.account_ref, risk.server_ref),
        (assurance.expected_account_ref, assurance.expected_server_ref),
    ):
        if (account is not None and account != account_ref) or (
            broker_server is not None and broker_server != server_ref
        ):
            raise ValueError("refuse to rebind an existing account configuration")
    if worker.execution.mode.value != "PAPER" or worker.execution.demo_enabled:
        raise ValueError("refuse to convert an execution-enabled configuration")
    if risk.currency != profile.account_currency:
        raise ValueError("account-currency scope differs from observed evidence")
    previous_manifest = root / "config/paper-setup.windows.json"
    if previous_manifest.exists():
        previous = json.loads(previous_manifest.read_text())
        previous_worker = WorkerConfig.model_validate_json(
            Path(previous["worker_config"]).read_text()
        )
        if (
            previous_worker.execution.account_ref != account_ref
            or previous_worker.execution.server_ref != server_ref
        ):
            raise ValueError("refuse to switch the prepared account")
    state = root / worker.state_root / "execution.sqlite3"
    if state.exists():
        with closing(sqlite3.connect(state.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            if any(
                row[0] != account_ref
                for row in db.execute("SELECT DISTINCT account FROM execution_orders")
            ):
                raise ValueError("existing execution history belongs to another account")
    parent = root / "config/paper-generated"
    if parent.is_symlink():
        raise ValueError("unsafe generated configuration directory")
    parent.mkdir(exist_ok=True)
    folder = parent / (now.strftime("%Y%m%dT%H%M%SZ-") + uuid4().hex[:8])
    manifest = root / "config/paper-setup.windows.json"
    with ExitStack() as locks:
        locks.enter_context(ProcessLock("supervisor-" + account_ref))
        locks.enter_context(ProcessLock("worker-" + account_ref))
        folder.mkdir(mode=0o700)
        try:
            identity = BrokerIdentity(
                broker=profile.broker, account_ref=account_ref, server_ref=server_ref
            )
            schedules: dict[Symbol, VerifiedSchedule] = {}
            cost_files: dict[Symbol, Path] = {}
            caps = dict(assurance.max_spread_points)
            allowances = dict(risk.cost_per_lot)
            for symbol, evidence in profile.instruments.items():
                spec = TradingSpecification.model_validate(
                    {**evidence.specification, "identity": identity}
                )
                if spec.mapping.symbol != symbol:
                    raise ValueError("evidence instrument mismatch")
                schedule = VerifiedSchedule.model_validate(
                    {**evidence.schedule, "server_ref": server_ref}
                )
                if (
                    schedule.broker_symbol != spec.mapping.broker_symbol
                    or schedule.valid_until <= now
                ):
                    raise ValueError("session evidence expired or symbol binding differs")
                schedules[symbol] = schedule
                caps[symbol] = min(
                    caps.get(symbol, evidence.max_spread_points), evidence.max_spread_points
                )
                costs = ExecutionCosts(
                    account_currency="USD",
                    quote_currency="USD",
                    contract_size=float(spec.contract_size),
                    point=float(spec.point),
                    tick_size=float(spec.tick_size),
                    volume_step=float(spec.volume_step),
                    volume_min=float(spec.volume_min),
                    volume_max=float(spec.volume_max),
                    lots=float(spec.volume_min),
                    cash=10000,
                    margin_fraction=1,
                    fallback_spread_points=evidence.max_spread_points,
                    commission_bps_per_side=0,
                    commission_per_lot_per_side=0,
                    slippage_bps_per_side=profile.slippage_bps_per_side,
                    swap_long_per_lot_day=0,
                    swap_short_per_lot_day=0,
                    triple_swap_weekday=2,
                    rollover_timezone=profile.timezone,
                    rollover_hour=0,
                    rollover_weekdays=tuple(range(7)),
                    verified=False,
                    reference=(
                        "Octa observed contract/zero commission/swap-free terms; PAPER planning: "
                        "slippage 1bp/side, cash USD10000, unlevered margin. Rollover fields "
                        "inactive because swap is zero. Not measured execution or approved "
                        "strategy evidence."
                    ),
                )
                current = CurrentCosts(
                    account_ref=account_ref,
                    server_ref=server_ref,
                    broker_symbol=spec.mapping.broker_symbol,
                    observed_at=profile.observed_at,
                    valid_until=profile.observed_at + timedelta(hours=24),
                    costs=costs,
                )
                cost_files[symbol] = folder / (symbol.value + "-costs.json")
                atomic_json(cost_files[symbol], current.model_dump(mode="json"))
                allowance = max(
                    Decimal(
                        str(2 * evidence.reference_price * profile.slippage_bps_per_side / 10000)
                    )
                    * spec.contract_size,
                    Decimal(str(2 * evidence.max_spread_points)) * spec.point * spec.contract_size,
                )
                allowances[symbol] = max(allowances.get(symbol, Decimal(0)), allowance)
            schedule_file = folder / "sessions.json"
            atomic_json(schedule_file, ScheduleFile(schedules=schedules).model_dump(mode="json"))
            readonly = ReadOnlyPolicy.model_validate(
                {
                    **settings.mt5.read_only.model_dump(),
                    "broker_time_zone": profile.timezone,
                    "broker_time_reference": profile.time_reference,
                    "bar_anchors": profile.bar_anchors,
                    "schedule_file": schedule_file,
                    "symbol_overrides": {
                        symbol: value.broker_symbol for symbol, value in schedules.items()
                    },
                }
            )
            environment = {
                "CODEX_TRADING_MODE": "PAPER",
                "CODEX_TRADING_MT5__READ_ONLY__BROKER_TIME_ZONE": readonly.broker_time_zone,
                "CODEX_TRADING_MT5__READ_ONLY__BROKER_TIME_REFERENCE": (
                    readonly.broker_time_reference
                ),
                "CODEX_TRADING_MT5__READ_ONLY__BAR_ANCHORS": json.dumps(
                    {key.value: value.isoformat() for key, value in readonly.bar_anchors.items()}
                ),
                "CODEX_TRADING_MT5__READ_ONLY__SCHEDULE_FILE": str(schedule_file),
                "CODEX_TRADING_MT5__READ_ONLY__SYMBOL_OVERRIDES": json.dumps(
                    {key.value: value for key, value in readonly.symbol_overrides.items()}
                ),
            }
            risk = PortfolioPolicy.model_validate(
                {
                    **risk.model_dump(),
                    "account_ref": account_ref,
                    "server_ref": server_ref,
                    "kill_switch": True,
                    "cost_per_lot": allowances,
                }
            )
            assurance = AssurancePolicy.model_validate(
                {
                    **assurance.model_dump(),
                    "expected_account_ref": account_ref,
                    "expected_server_ref": server_ref,
                    "max_spread_points": caps,
                }
            )
            atomic_json(folder / "portfolio.json", risk.model_dump(mode="json"))
            atomic_json(folder / "assurance.json", assurance.model_dump(mode="json"))
            intelligence = IntelligencePolicy.model_validate_json(
                (root / worker.intelligence_policy).read_text()
            )
            intelligence = IntelligencePolicy.model_validate(
                {
                    **intelligence.model_dump(),
                    "trusted_source_hosts": tuple(
                        dict.fromkeys(
                            (
                                *intelligence.trusted_source_hosts,
                                "www.forexfactory.com",
                                "www.octabroker.com",
                                "www.coindesk.com",
                            )
                        )
                    ),
                }
            )
            atomic_json(folder / "intelligence.json", intelligence.model_dump(mode="json"))
            calendar = CalendarConfig.model_validate_json(
                (root / "config/forex-factory.ready.json").read_text()
            )
            calendar = CalendarConfig.model_validate(
                {**calendar.model_dump(), "database": root / "var/calendar.sqlite3"}
            )
            atomic_json(folder / "calendar.json", calendar.model_dump(mode="json"))
            news = NewsConfig.model_validate_json((root / "config/news.json").read_text())
            news = NewsConfig.model_validate(
                {
                    **news.model_dump(),
                    "database": root / "var/news.sqlite3",
                    "output": root / "var/fundamentals-news.json",
                }
            )
            atomic_json(folder / "news.json", news.model_dump(mode="json"))
            if not news.output.exists():
                news.output.parent.mkdir(parents=True, exist_ok=True)
                atomic_json(news.output, {"schema_version": 1, "facts": [], "feeds": []})
            execution = ExecutionPolicy.model_validate(
                {
                    **worker.execution.model_dump(),
                    "account_ref": account_ref,
                    "server_ref": server_ref,
                    "mode": "PAPER",
                    "demo_enabled": False,
                }
            )
            prepared = WorkerConfig.model_validate(
                {
                    **worker.model_dump(),
                    "execution": execution,
                    "registry": root / worker.registry,
                    "evidence_files": tuple(root / path for path in worker.evidence_files),
                    "assurance_policy": folder / "assurance.json",
                    "risk_policy": folder / "portfolio.json",
                    "intelligence_policy": folder / "intelligence.json",
                    "fundamentals": news.output,
                    "calendar_config": folder / "calendar.json",
                    "costs": cost_files,
                    "state_root": root / worker.state_root,
                    "emergency_disable": root / worker.emergency_disable,
                }
            )
            atomic_json(folder / "worker.json", prepared.model_dump(mode="json"))
            prepared.emergency_disable.parent.mkdir(parents=True, exist_ok=True)
            prepared.emergency_disable.touch()
            report: dict[str, Any] = {
                "mode": "PAPER",
                "worker_config": str(folder / "worker.json"),
                "news_config": str(folder / "news.json"),
                "calendar_config": str(folder / "calendar.json"),
                "environment": environment,
                "configured_at": now.isoformat(),
                "broker_connected": False,
                "credentials_copied": False,
                "strategy_authorizations": len(
                    StrategyCatalog.load(prepared.registry).manifest.authorizations
                ),
                "new_entries_enabled": False,
                "cost_assumptions_verified": False,
                "observed_costs_fresh": now < profile.observed_at + timedelta(hours=24),
                "spread_cap_scope": "PROVISIONAL_PAPER_SAFETY_CEILINGS_NOT_PROFITABILITY_EVIDENCE",
                "remaining": [
                    "Fresh source collection and any reported provider failures",
                    "Historical market-session coverage outside supplied validity",
                    "Review cost/slippage assumptions before authorizing entries",
                    "Exact-version historical validation and PAPER strategy authorization",
                ],
            }
            atomic_json(manifest, report)
            return report
        except BaseException:
            shutil.rmtree(folder)
            raise


def main() -> int:
    parser = argparse.ArgumentParser(
        description="One-step PAPER preparation; no broker/network access"
    )
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--env-file", type=Path, default=Path(".env.windows"))
    args = parser.parse_args()
    try:
        report = prepare(args.root, args.env_file)
        print(json.dumps({key: value for key, value in report.items() if key != "environment"}))
        return 0
    except Exception:
        print('{"error":"PAPER_PREPARATION_FAILED","trading_enabled":false}')
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
