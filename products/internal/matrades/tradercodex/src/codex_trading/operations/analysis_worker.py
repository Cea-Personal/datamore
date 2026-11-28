"""Read-only MT5 input worker. No transport, order submission or strategy activation."""

import argparse
import json
import signal
import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

from codex_trading.calendar.fundamental import StoredCalendarSource
from codex_trading.calendar.models import CalendarConfig
from codex_trading.config import Settings
from codex_trading.execution.analysis import PreparedAnalysis, collect_analysis
from codex_trading.execution.store import ExecutionStore
from codex_trading.execution.worker import WorkerConfig, load_json
from codex_trading.intelligence.engine import MarketIntelligenceEngine
from codex_trading.intelligence.models import BarSeries, IntelligencePolicy
from codex_trading.models import Symbol
from codex_trading.mt5.adapter import MT5ReadOnlyAdapter
from codex_trading.mt5.history import HistoryStore
from codex_trading.mt5.schemas import Timeframe
from codex_trading.operations.lock import ProcessLock
from codex_trading.operations.monitoring import OperationsStore
from codex_trading.portfolio.store import digest
from codex_trading.strategies.evidence import implementation_digest


class AnalysisCollector:
    def __init__(
        self,
        config: WorkerConfig,
        settings: Settings,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        adapter: MT5ReadOnlyAdapter | None = None,
    ) -> None:
        self.config, self.settings, self.clock = config, settings, clock
        self.adapter = adapter or MT5ReadOnlyAdapter(settings.mt5, clock=clock)
        self.history = HistoryStore(settings.storage.parquet_root)
        self.state = ExecutionStore(config.state_root / "execution.sqlite3")
        self.ops = OperationsStore(config.state_root / "operations.sqlite3")
        self.analysis = MarketIntelligenceEngine(
            IntelligencePolicy.model_validate_json(load_json(config.intelligence_policy))
        )
        self.calendar_source = (
            StoredCalendarSource(
                CalendarConfig.model_validate_json(load_json(config.calendar_config))
            )
            if config.calendar_config
            else None
        )
        self.report_series: dict[tuple[Symbol, Timeframe], BarSeries] = {}

    def scan_progress(self, symbol: Symbol, phase: str, timeframe: Timeframe | None = None) -> None:
        self.ops.health("analysis_inputs", "DEGRADED", phase, self.clock(), ttl=120)
        self.state.status(
            "input_progress",
            self.clock(),
            json.dumps(
                {
                    "symbol": symbol.value,
                    "timeframe": timeframe.value if timeframe else None,
                    "phase": phase,
                }
            ),
        )

    def collect(self, symbol: Symbol) -> PreparedAnalysis:
        context, fundamentals = collect_analysis(self, symbol, self.clock())
        identity = self.adapter.identity
        if (
            identity.account_ref != self.config.execution.account_ref
            or identity.server_ref != self.config.execution.server_ref
        ):
            raise PermissionError("analysis account changed")
        prepared = PreparedAnalysis(
            account_ref=identity.account_ref,
            server_ref=identity.server_ref,
            code_sha256=implementation_digest(),
            config_sha256=digest(
                self.config.model_dump_json() + self.settings.mt5.read_only.model_dump_json()
            ),
            created_at=self.clock(),
            context=context,
            fundamentals=fundamentals,
        )
        self.state.status("prepared:" + symbol.value, self.clock(), prepared.model_dump_json())
        return prepared

    def repair_one(self) -> bool:
        """One narrow broker recheck, with durable pacing; never infer a closure."""
        now = self.clock()
        with self.state.transaction() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS history_repairs "
                "(key TEXT PRIMARY KEY, attempts INTEGER, retry_at TEXT)"
            )
        for symbol in Symbol:
            for timeframe in (Timeframe.M5, Timeframe.M15, Timeframe.H1):
                manifests = self.history.manifests(
                    self.adapter.identity.account_ref,
                    symbol,
                    timeframe,
                    window=(now - timedelta(days=3), now),
                    policy=self.adapter.history_policy_digest(),
                    verify=False,
                )
                missing = sorted({t for m in manifests for t in m.missing_opens})
                for stamp in missing[:10]:
                    key = digest(symbol.value + timeframe.value + stamp.isoformat())
                    with self.state.transaction() as db:
                        row = db.execute(
                            "SELECT attempts,retry_at FROM history_repairs WHERE key=?", (key,)
                        ).fetchone()
                        if row and (row[0] >= 3 or datetime.fromisoformat(row[1]) > now):
                            continue
                        db.execute(
                            "INSERT OR REPLACE INTO history_repairs VALUES(?,?,?)",
                            (
                                key,
                                row[0] + 1 if row else 1,
                                (now + timedelta(minutes=15)).isoformat(),
                            ),
                        )
                    end = self.adapter.broker_time_basis.advance(stamp, timeframe.duration)
                    batch = self.adapter.history(symbol, timeframe, stamp, end)
                    self.history.save(batch, self.adapter.history_policy_digest())
                    self.ops.health(
                        "history_repair",
                        "OK" if batch.candles else "BLOCKED",
                        "BROKER_GAP_RECHECKED" if batch.candles else "GAP_UNRESOLVED",
                        self.clock(),
                    )
                    return True
        return False


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only background history and analysis")
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--env-file", type=Path, required=True)
    parser.add_argument("--stop-file", type=Path, required=True)
    args = parser.parse_args()
    stopped = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stopped.set())
    try:
        config = WorkerConfig.model_validate_json(load_json(args.config))
        settings = Settings(_env_file=args.env_file)
        collector = AnalysisCollector(config, settings)
        last: dict[Symbol, str] = {}
        with (
            ProcessLock("analysis-" + (config.execution.account_ref or "unbound")),
            collector.adapter,
        ):
            while not stopped.is_set() and not args.stop_file.exists():
                for symbol in Symbol:
                    if stopped.is_set() or args.stop_file.exists():
                        break
                    boundary = str(int(collector.clock().timestamp()) // 900)
                    if last.get(symbol) == boundary:
                        continue
                    try:
                        collector.collect(symbol)
                        last[symbol] = boundary
                    except Exception:
                        collector.ops.health(
                            "analysis:" + symbol.value,
                            "BLOCKED",
                            "ANALYSIS_INPUTS_UNAVAILABLE",
                            collector.clock(),
                            ttl=60,
                        )
                try:
                    collector.repair_one()
                except Exception:
                    collector.ops.health(
                        "history_repair",
                        "BLOCKED",
                        "BROKER_GAP_RECHECK_FAILED",
                        collector.clock(),
                    )
                stopped.wait(2)
        return 0
    except Exception:
        print('{"error":"ANALYSIS_INPUT_WORKER_FAILED","trading_enabled":false}')
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
