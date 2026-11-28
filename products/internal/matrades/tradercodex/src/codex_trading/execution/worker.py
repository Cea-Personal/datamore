"""Candle-close pipeline and frequent protective management independent of Codex."""

import argparse
import json
import signal
import threading
from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal
from logging.handlers import RotatingFileHandler
from pathlib import Path
from uuid import uuid4

from pydantic import Field, field_validator

from codex_trading.assurance.engine import TradeAssuranceEngine
from codex_trading.assurance.models import (
    AssurancePolicy,
    AssuranceRequest,
    CurrentCosts,
    ExecutionInputs,
)
from codex_trading.assurance.store import SQLiteAssuranceJournal
from codex_trading.calendar.fundamental import StoredCalendarSource
from codex_trading.calendar.models import CalendarConfig
from codex_trading.config import Settings
from codex_trading.execution.analysis import PreparedAnalysis, collect_analysis
from codex_trading.execution.engine import ExecutionEngine
from codex_trading.execution.management import PositionManager
from codex_trading.execution.models import ExecutionPolicy, ManagementObservation, OrderState
from codex_trading.execution.native import OfficialDemoTransport
from codex_trading.execution.paper import shadow_book
from codex_trading.execution.store import ExecutionStore
from codex_trading.intelligence.engine import MarketIntelligenceEngine
from codex_trading.intelligence.models import (
    BarSeries,
    Direction,
    FundamentalBundle,
    IntelligencePolicy,
    MarketOutlook,
)
from codex_trading.logging import JsonFormatter, configure_logging
from codex_trading.models import ExecutionMode, Model, Symbol
from codex_trading.mt5.adapter import MT5ReadOnlyAdapter
from codex_trading.mt5.errors import MT5Error
from codex_trading.mt5.history import HistoryStore
from codex_trading.mt5.schemas import Timeframe
from codex_trading.operations.lock import ProcessLock
from codex_trading.operations.monitoring import AlertKind, OperationsStore, SetupAlert
from codex_trading.portfolio.broker import collect_book
from codex_trading.portfolio.engine import PortfolioRiskEngine
from codex_trading.portfolio.models import BrokerBook, PortfolioPolicy
from codex_trading.portfolio.store import RiskStore
from codex_trading.strategies.models import StrategyValidation
from codex_trading.strategies.registry import StrategyCatalog
from codex_trading.strategies.selection import StrategySelector

FRAMES = (Timeframe.D1, Timeframe.H4, Timeframe.H1, Timeframe.M15, Timeframe.M5)


class WorkerConfig(Model):
    execution: ExecutionPolicy = Field(default_factory=ExecutionPolicy)
    registry: Path = Path("config/strategies.json")
    evidence_files: tuple[Path, ...] = ()
    assurance_policy: Path = Path("config/assurance.json")
    risk_policy: Path = Path("config/portfolio.json")
    intelligence_policy: Path = Path("config/intelligence.json")
    fundamentals: Path = Path("config/fundamentals.example.json")
    calendar_config: Path | None = None
    costs: dict[Symbol, Path] = Field(default_factory=dict)
    state_root: Path = Path("var")
    emergency_disable: Path = Path("var/EMERGENCY_DISABLE")
    history_bars: int = Field(default=300, ge=220, le=2000)
    inline_analysis: bool = (
        False  # Explicit offline diagnostics only; prepared startup uses background.
    )
    poll_seconds: float = Field(default=1, ge=0.2, le=5)
    read_snapshot: Path | None = None
    snapshot_interval_seconds: int = Field(default=5, ge=1, le=30)

    @field_validator(
        "registry",
        "assurance_policy",
        "risk_policy",
        "intelligence_policy",
        "fundamentals",
        "state_root",
        "emergency_disable",
        mode="before",
    )
    @classmethod
    def path_defaults(cls, value: object) -> object:
        # JSON-mode validation also visits Python defaults with validate_default enabled.
        return str(value) if isinstance(value, Path) else value


def load_json(path: Path) -> str:
    if "research" in path.resolve().parts:
        raise ValueError("runtime configuration cannot be loaded from research")
    return path.read_text(encoding="utf-8")


class TradingWorker:
    def __init__(
        self,
        config: WorkerConfig,
        settings: Settings,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        adapter: MT5ReadOnlyAdapter | None = None,
    ) -> None:
        self.config, self.settings, self.clock = config, settings, clock
        if settings.mode != config.execution.mode:
            raise ValueError("environment and worker modes differ")
        self.adapter = adapter or MT5ReadOnlyAdapter(settings.mt5, clock=clock)
        self.state = ExecutionStore(config.state_root / "execution.sqlite3")
        if any(
            r.account_ref != config.execution.account_ref or r.risk.mode != config.execution.mode
            for r in self.state.records()
        ):
            raise ValueError("execution state account/mode scope mismatch")
        self.risk_store = RiskStore(config.state_root / "portfolio.sqlite3")
        self.ops = OperationsStore(config.state_root / "operations.sqlite3")
        self.assurance_store = SQLiteAssuranceJournal(config.state_root / "assurance.sqlite3")
        self.history = HistoryStore(settings.storage.parquet_root)
        self.catalog = StrategyCatalog.load(config.registry)
        self.records = tuple(
            StrategyValidation.model_validate_json(load_json(p)) for p in config.evidence_files
        )
        intelligence = IntelligencePolicy.model_validate_json(load_json(config.intelligence_policy))
        self.analysis = MarketIntelligenceEngine(intelligence)
        self.calendar_source = (
            StoredCalendarSource(
                CalendarConfig.model_validate_json(load_json(config.calendar_config))
            )
            if config.calendar_config
            else None
        )
        self.calendar_policy = self.calendar_source.config if self.calendar_source else None
        self.selector = StrategySelector(self.catalog, self.records, intelligence)
        self.assurance = TradeAssuranceEngine(
            self.catalog,
            self.records,
            AssurancePolicy.model_validate_json(load_json(config.assurance_policy)),
            self.assurance_store,
            intelligence,
        )
        self.risk_policy = PortfolioPolicy.model_validate_json(load_json(config.risk_policy))
        if (
            config.execution.account_ref != self.risk_policy.account_ref
            or config.execution.server_ref != self.risk_policy.server_ref
        ):
            raise ValueError("execution/risk account scopes differ")
        self.risk = PortfolioRiskEngine(
            self.risk_policy, self.risk_store, self.assurance_store, self.adapter
        )
        self.owner = str(uuid4())
        self.executor = ExecutionEngine(
            config.execution,
            self.state,
            self.risk_store,
            self.assurance_store,
            self.catalog,
            self.adapter,
            self.owner,
            clock,
            emergency_file=config.emergency_disable.exists,
            book_supplier=self.book,
            configuration_valid=self.configuration_unchanged,
        )
        if config.execution.mode == ExecutionMode.DEMO:
            self.executor.transport = OfficialDemoTransport(
                config.execution,
                self.executor.fence,
                clock,
                broker_time_basis=self.adapter.broker_time_basis,
            )
        self.manager = PositionManager(self.executor)
        self.stopping = threading.Event()
        self.last_scan: str | None = None
        self.last_prepared: dict[Symbol, datetime] = {}
        self.contexts: dict[Symbol, MarketOutlook] = {}
        self.report_series: dict[tuple[Symbol, Timeframe], BarSeries] = {}
        self.last_export: datetime | None = None
        self.management_ready = False
        with self.state.transaction() as db:
            db.execute(
                "INSERT OR REPLACE INTO operator_manifest VALUES(1,?)",
                (self.catalog.manifest.model_dump_json(),),
            )

    def configuration_unchanged(self) -> bool:
        try:
            return (
                StrategyCatalog.load(self.config.registry).manifest == self.catalog.manifest
                and PortfolioPolicy.model_validate_json(load_json(self.config.risk_policy))
                == self.risk_policy
                and AssurancePolicy.model_validate_json(load_json(self.config.assurance_policy))
                == self.assurance.policy
                and (
                    self.config.calendar_config is None
                    or CalendarConfig.model_validate_json(load_json(self.config.calendar_config))
                    == self.calendar_policy
                )
            )
        except Exception:
            return False

    def book(self) -> BrokerBook:
        last = self.risk_store.last_observed(self.config.execution.account_ref or "")
        book = collect_book(
            self.adapter, self.clock(), datetime.fromisoformat(last) if last else None
        )
        return (
            shadow_book(book, self.state, self.adapter)
            if self.config.execution.mode == ExecutionMode.PAPER
            else book
        )

    def _manage(self) -> None:
        previous_states = {r.signal_id: r.state for r in self.state.records()}
        failures = 0
        self.management_ready = False
        for operation in (
            self.executor.reconcile,
            self.executor.cancel_disabled_entries,
            self.manager.reconcile,
        ):
            try:
                operation()
            except Exception:
                # Persist NO NEW ENTRY before continuing protection of known positions.
                # Failed reconciliation never grants authority to scan or submit.
                self.risk_store.disable(
                    self.config.execution.account_ref or "",
                    "BROKER_RECONCILIATION_UNAVAILABLE",
                )
                failures += 1
        for rec in self.state.records():
            if (
                rec.state == OrderState.CLOSED
                and previous_states.get(rec.signal_id) != OrderState.CLOSED
            ):
                self.ops.alert(rec.signal_id, AlertKind.PROTECTIVE, self.clock(), rec.risk.symbol)
            observation = None
            context = self.contexts.get(rec.risk.symbol)
            if context and context.as_of <= self.clock() < context.valid_until:
                frame = next((f for f in context.frames if f.timeframe == Timeframe.M15), None)
                if (
                    frame
                    and frame.last_closed_at
                    and frame.features.get("atr")
                    and frame.features.get("close")
                ):
                    observation = ManagementObservation(
                        observed_at=context.as_of,
                        closed_at=frame.last_closed_at,
                        close=Decimal(str(frame.features["close"])),
                        atr=Decimal(str(frame.features["atr"])),
                        invalidated=context.higher_timeframe_direction
                        not in {
                            Direction.UNKNOWN,
                            (Direction.BULLISH if rec.request.side == 0 else Direction.BEARISH),
                        },
                    )
            before = rec.state
            try:
                self.manager.manage(rec, observation)
            except Exception:
                failures += 1
                self.ops.health(
                    "management:" + rec.risk.symbol.value,
                    "BLOCKED",
                    "POSITION_INPUT_UNAVAILABLE",
                    self.clock(),
                )
                continue
            after = self.state.get(rec.signal_id)
            if after and before != OrderState.CLOSED and after.state == OrderState.CLOSED:
                self.ops.alert(rec.signal_id, AlertKind.PROTECTIVE, self.clock(), rec.risk.symbol)
        self.ops.health(
            "trade_management",
            "DEGRADED" if failures else "OK",
            "POSITION_INPUT_UNAVAILABLE" if failures else "POSITIONS_RECONCILED",
            self.clock(),
        )
        self.management_ready = failures == 0
        self.ops.health(
            "execution",
            "BLOCKED" if failures else "OK",
            "RECONCILIATION_UNAVAILABLE" if failures else "STATE_MACHINE_AVAILABLE",
            self.clock(),
        )

    def scan_progress(self, symbol: Symbol, phase: str, timeframe: Timeframe | None = None) -> None:
        """Real checkpoints, not a timer that could make a blocked SDK call look healthy."""
        if phase not in {"HISTORY_REQUEST", "HISTORY_RECEIVED", "READING_HISTORY", "ANALYZING"}:
            raise ValueError("unknown scan phase")
        now = self.clock()
        self.state.lease(
            self.config.execution.account_ref or "",
            self.owner,
            now,
            self.config.execution.lease_seconds,
        )
        self.state.status(
            "scan_progress",
            now,
            json.dumps(
                {
                    "symbol": symbol.value,
                    "timeframe": timeframe.value if timeframe else None,
                    "phase": phase,
                }
            ),
        )
        self.ops.health("worker", "DEGRADED", "ANALYSIS_CYCLE_IN_PROGRESS", now)
        self.ops.health("scanner", "DEGRADED", phase, now)
        self.ops.health("journal", "OK", "SCAN_PROGRESS_PERSISTED", now)
        self.publish_snapshot()

    def publish_snapshot(self) -> None:
        if not self.config.read_snapshot:
            return
        now = self.clock()
        if self.settings.ai_read.signing_key and (
            self.last_export is None
            or (now - self.last_export).total_seconds() >= self.config.snapshot_interval_seconds
        ):
            from codex_trading.ai.publisher import projection
            from codex_trading.ai.snapshot import publish

            snapshot = projection(
                self.state,
                self.ops,
                now,
                self.config.execution.mode,
                self.catalog.manifest,
                self.records,
                self.risk_store.status(self.config.execution.account_ref or ""),
                tuple(self.report_series.values()),
                self.risk_store.equity_history(self.config.execution.account_ref or ""),
            )
            publish(snapshot, self.config.read_snapshot, self.settings.ai_read.signing_key)
            self.last_export = now

    def scan(
        self,
        symbol: Symbol,
        now: datetime,
        prepared: tuple[MarketOutlook, FundamentalBundle] | None = None,
    ) -> None:
        context, fundamentals = prepared or collect_analysis(self, symbol, now, self._manage)
        if not getattr(self, "management_ready", True):
            return
        self.contexts[symbol] = context
        now = self.clock()
        selection = self.selector.select(
            context,
            now,
            mode=self.config.execution.mode,
            tick_size=self.adapter.specification(symbol).tick_size,
        )
        self.state.status("setups:" + symbol.value, now, selection.model_dump_json())
        for candidate in selection.candidates:
            if self.state.get(candidate.signal_id):
                continue
            self.state.lease(
                self.config.execution.account_ref or "",
                self.owner,
                self.clock(),
                self.config.execution.lease_seconds,
            )
            costs = (
                CurrentCosts.model_validate_json(load_json(self.config.costs[symbol]))
                if symbol in self.config.costs
                else None
            )
            execution = ExecutionInputs(
                account=self.adapter.account(),
                quote=self.adapter.current_quote(symbol),
                specification=self.adapter.specification(symbol),
                health=self.adapter.health(),
                costs=costs,
                schedule=self.adapter._schedule(self.adapter.mapping(symbol)),
            )
            assessment = self.assurance.evaluate(
                AssuranceRequest(
                    candidate=candidate,
                    context=context,
                    fundamentals=fundamentals,
                    execution=execution,
                ),
                now=self.clock(),
                mode=self.config.execution.mode,
            )
            self.state.status(
                "assurance:" + symbol.value, self.clock(), assessment.model_dump_json()
            )
            if assessment.decision != "APPROVE_FOR_RISK_REVIEW":
                self.ops.alert(assessment.report_id, AlertKind.ASSURANCE, self.clock(), symbol)
            if assessment.decision == "APPROVE_FOR_RISK_REVIEW":
                decision = self.risk.evaluate(
                    assessment, self.book(), self.adapter.specification(symbol), self.clock()
                )
                self.state.status("risk", self.clock(), decision.model_dump_json())
                if decision.decision == "RESERVED":
                    self.ops.alert(
                        candidate.signal_id,
                        AlertKind.QUALIFIED,
                        self.clock(),
                        symbol,
                        details=SetupAlert(
                            strategy_id=candidate.strategy_id,
                            version=candidate.strategy_version,
                            direction=candidate.direction.value,
                            entry=float(decision.entry),
                            stop=float(decision.stop),
                            target=float(decision.target),
                            expires_at=decision.valid_until,
                            evidence_ref=assessment.report_id,
                        ),
                    )
                    try:
                        result = self.executor.submit(decision)
                    except Exception:
                        if self.state.get(decision.signal_id) is None:
                            self.risk_store.release(decision.signal_id, proven_not_submitted=True)
                        raise
                    kind = (
                        AlertKind.REJECTED
                        if result.state == OrderState.REJECTED
                        else (
                            AlertKind.CRITICAL
                            if result.state == OrderState.UNKNOWN
                            else AlertKind.EXECUTED
                        )
                    )
                    self.ops.alert(candidate.signal_id, kind, self.clock(), symbol)

    def scan_prepared(self, symbol: Symbol, now: datetime) -> None:
        from codex_trading.portfolio.store import digest
        from codex_trading.strategies.evidence import implementation_digest

        with self.state.transaction() as db:
            row = db.execute(
                "SELECT payload FROM worker_status WHERE component=?", ("prepared:" + symbol.value,)
            ).fetchone()
        if not row:
            self.ops.health(
                "analysis:" + symbol.value, "BLOCKED", "WAITING_FOR_ANALYSIS_INPUT", now
            )
            return
        item = PreparedAnalysis.model_validate_json(row[0])
        expected = digest(
            self.config.model_dump_json() + self.settings.mt5.read_only.model_dump_json()
        )
        if (
            item.account_ref != self.config.execution.account_ref
            or item.server_ref != self.config.execution.server_ref
            or item.code_sha256 != implementation_digest()
            or item.config_sha256 != expected
            or item.context.symbol != symbol
            or not item.context.as_of <= item.created_at <= now < item.context.valid_until
        ):
            raise ValueError("stale or mismatched prepared analysis")
        self.contexts[symbol] = item.context
        if self.last_prepared.get(symbol) == item.context.as_of:
            return
        self.scan(symbol, now, (item.context, item.fundamentals))
        self.last_prepared[symbol] = item.context.as_of

    def step(self) -> None:
        now = self.clock()
        account = self.config.execution.account_ref
        if not account:
            raise ValueError("configure one account before starting the worker")
        self.ops.health("worker", "DEGRADED", "CONTROL_CYCLE_STARTED", now)
        self.state.lease(account, self.owner, now, self.config.execution.lease_seconds)
        # Protection must receive its turn even if portfolio valuation cannot be
        # established (for example a closed market alongside a tradable market).
        self._manage()
        if not getattr(self, "management_ready", True):
            self.ops.health("scanner", "BLOCKED", "RECONCILIATION_UNAVAILABLE", self.clock())
            self.ops.health(
                "worker", "DEGRADED", "MANAGEMENT_ONLY_NEW_ENTRIES_DISABLED", self.clock()
            )
            self.publish_snapshot()
            return
        book = self.book()
        self.risk.observe(book, self.clock())
        self.state.status("portfolio", self.clock(), book.model_dump_json())
        for component in ("risk", "terminal", "broker", "account_identity"):
            self.ops.health(component, "OK", "BROKER_STATE_CONFIRMED", self.clock())
        status = self.risk_store.status(account)
        if status and status.lockout:
            self.ops.health("risk", "BLOCKED", "PERSISTENT_RISK_LOCKOUT", self.clock())
            self.ops.alert(account + status.lockout, AlertKind.LOCKOUT, self.clock())
        if self.risk_policy.kill_switch or self.config.emergency_disable.exists():
            self.ops.health("risk", "BLOCKED", "NEW_ENTRIES_DISABLED", self.clock())
        if status and status.peak_equity > 0:
            tier = (
                int(
                    max(
                        Decimal(0),
                        (status.peak_equity - book.account.equity) / status.peak_equity * 100,
                    )
                )
                // 2
            )
            if tier:
                self.ops.alert(account + str(tier), AlertKind.DRAWDOWN, self.clock())
        for symbol in Symbol:
            try:
                quote = self.adapter.current_quote(symbol)
                self.state.status("quote:" + symbol.value, self.clock(), quote.model_dump_json())
                self.ops.health(
                    "market_data:" + symbol.value, "OK", "FRESH_BROKER_QUOTE", self.clock(), ttl=10
                )
            except Exception as error:
                reason = (
                    "BROKER_QUOTE_" + error.kind.value.upper()
                    if isinstance(error, MT5Error)
                    else "BROKER_QUOTE_UNAVAILABLE"
                )
                self.state.status(
                    "quote_failure:" + symbol.value,
                    self.clock(),
                    json.dumps({"reason": reason}),
                )
                self.ops.health(
                    "market_data:" + symbol.value,
                    "BLOCKED",
                    reason,
                    self.clock(),
                )
                self.ops.alert(
                    symbol.value + str(int(now.timestamp()) // 300),
                    AlertKind.DATA,
                    self.clock(),
                    symbol,
                )
        self._manage()
        if any(
            r.state in {OrderState.UNKNOWN, OrderState.SUBMITTING} or r.blocked
            for r in self.state.records()
        ):
            self.state.status("scanner", now, json.dumps({"status": "BLOCKED_UNKNOWN_ORDER"}))
            self.ops.health("worker", "DEGRADED", "UNKNOWN_ORDER_MANAGEMENT_ONLY", self.clock())
            self.ops.health("scanner", "BLOCKED", "BLOCKED_UNKNOWN_ORDER", self.clock())
            self.ops.health("journal", "OK", "ORDER_SUSPENSION_PERSISTED", self.clock())
            self.publish_snapshot()
            return
        boundary = str(int(now.timestamp()) // 900)
        if not self.config.inline_analysis or boundary != self.last_scan:
            for symbol in Symbol:
                try:
                    if self.config.inline_analysis:
                        self.scan(symbol, now)
                    else:
                        self.scan_prepared(symbol, now)
                except Exception as error:
                    reason = (
                        "SCAN_MT5_" + error.kind.value.upper()
                        if isinstance(error, MT5Error)
                        else "SCAN_INPUT_UNAVAILABLE"
                    )
                    self.state.status(
                        "scan_failure:" + symbol.value,
                        self.clock(),
                        json.dumps({"reason": reason}),
                    )
                    self.ops.health(
                        "analysis:" + symbol.value,
                        "BLOCKED",
                        reason,
                        self.clock(),
                        ttl=1000,
                    )
                    self.ops.alert(symbol.value + boundary, AlertKind.DATA, self.clock(), symbol)
            self.last_scan = boundary
            self.state.status(
                "scanner", self.clock(), json.dumps({"status": "OK", "bar": boundary})
            )
            self.state.status(
                "scan_progress", self.clock(), json.dumps({"phase": "CYCLE_COMPLETED"})
            )
        self.state.status(
            "worker",
            self.clock(),
            json.dumps({"status": "RUNNING", "mode": self.config.execution.mode.value}),
        )

        for component in ("worker", "scanner", "journal"):
            self.ops.health(component, "OK", "WORKER_CYCLE_COMPLETED", self.clock())

        self.publish_snapshot()

    def run(self) -> None:
        account = self.config.execution.account_ref
        if not account:
            raise ValueError("configure account before startup")
        logger = configure_logging(self.settings.log_level)
        log_path = self.config.state_root / "logs" / "worker.jsonl"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(
            log_path, maxBytes=10_000_000, backupCount=10, encoding="utf-8"
        )
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
        try:
            with ProcessLock("worker-" + account):
                self._run_loop()
        finally:
            logger.removeHandler(handler)
            handler.close()

    def _run_loop(self) -> None:
        try:
            self.adapter.connect()
            self.ops.alert(self.owner, AlertKind.STARTED, self.clock())
            for spec in self.catalog.manifest.strategies:
                if spec.state.value == "SUSPENDED":
                    self.ops.alert(
                        spec.strategy_id + spec.version, AlertKind.SUSPENDED, self.clock()
                    )
            while (
                not self.stopping.is_set()
                and not (self.config.state_root / "STOP_REQUESTED").exists()
            ):
                try:
                    self.step()
                except Exception:
                    self.ops.health("worker", "DEGRADED", "INPUT_OR_OPERATION_FAILED", self.clock())
                    health = self.adapter.health()
                    self.ops.alert(
                        str(int(self.clock().timestamp()) // 300),
                        AlertKind.MT5 if not health.broker_connected else AlertKind.CRITICAL,
                        self.clock(),
                    )
                    self.state.status(
                        "worker",
                        self.clock(),
                        json.dumps({"status": "DEGRADED", "reason": "INPUT_OR_OPERATION_FAILED"}),
                    )
                self.stopping.wait(self.config.poll_seconds)
        finally:
            try:
                if any(r.state == OrderState.ACCEPTED for r in self.state.records()):
                    self.executor.cancel_disabled_entries()
            except Exception:
                self.ops.alert(self.owner, AlertKind.CRITICAL, self.clock())
            self.adapter.disconnect()
            if self.config.execution.account_ref:
                self.state.release(self.config.execution.account_ref, self.owner)
            self.state.status("worker", self.clock(), json.dumps({"status": "STOPPED"}))
            self.ops.health("worker", "STOPPED", "GRACEFUL_SHUTDOWN", self.clock())


def main() -> int:
    parser = argparse.ArgumentParser(
        description="PAPER/explicit DEMO candle-close worker; LIVE unavailable"
    )
    parser.add_argument("--config", type=Path, default=Path("config/worker.json"))
    parser.add_argument("--env-file", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    try:
        config = WorkerConfig.model_validate_json(load_json(args.config))
        settings = Settings(_env_file=args.env_file)
        if args.check:
            StrategyCatalog.load(config.registry)
            PortfolioPolicy.model_validate_json(load_json(config.risk_policy))
            print('{"configuration":"VALID","broker_connected":false}')
            return 0
        worker = TradingWorker(config, settings)
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, lambda *_: worker.stopping.set())
        worker.run()
        return 0
    except Exception:
        print('{"error":"WORKER_CONFIGURATION_OR_OPERATION_FAILED"}')
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
