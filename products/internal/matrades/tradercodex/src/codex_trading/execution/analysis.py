"""Read-only history and deterministic analysis, isolated from the execution loop."""

import json
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Protocol

from codex_trading.calendar.fundamental import StoredCalendarSource, merge_bundles
from codex_trading.config import Settings
from codex_trading.execution.store import ExecutionStore
from codex_trading.intelligence.data import HistoryQuality, read_series
from codex_trading.intelligence.engine import MarketIntelligenceEngine
from codex_trading.intelligence.models import BarSeries, FundamentalBundle, MarketOutlook
from codex_trading.models import Digest, Model, Symbol, UtcTime
from codex_trading.mt5.adapter import MT5ReadOnlyAdapter
from codex_trading.mt5.history import HistoryStore, HistorySynchronizer
from codex_trading.mt5.schemas import Timeframe
from codex_trading.operations.monitoring import OperationsStore

if TYPE_CHECKING:
    from codex_trading.execution.worker import WorkerConfig

FRAMES = (Timeframe.D1, Timeframe.H4, Timeframe.H1, Timeframe.M15, Timeframe.M5)


class PreparedAnalysis(Model):
    account_ref: Digest
    server_ref: Digest
    code_sha256: Digest
    config_sha256: Digest
    created_at: UtcTime
    context: MarketOutlook
    fundamentals: FundamentalBundle


class AnalysisHost(Protocol):
    config: "WorkerConfig"
    settings: Settings
    adapter: MT5ReadOnlyAdapter
    history: HistoryStore
    state: ExecutionStore
    ops: OperationsStore
    analysis: MarketIntelligenceEngine
    calendar_source: StoredCalendarSource | None
    report_series: dict[tuple[Symbol, Timeframe], BarSeries]
    clock: Callable[[], datetime]

    def scan_progress(
        self, symbol: Symbol, phase: str, timeframe: Timeframe | None = None
    ) -> None: ...


def collect_history_window(
    self: AnalysisHost,
    symbol: Symbol,
    tf: Timeframe,
    now: datetime,
    between: Callable[[], None] = lambda: None,
) -> tuple[BarSeries | None, datetime, datetime, int]:
    """Seek actual closed candles, with a finite calendar lookback and unchanged quality checks."""
    anchor = self.settings.mt5.read_only.bar_anchors.get(tf)
    if anchor is None:
        raise ValueError("verified broker candle anchor missing")
    end = self.adapter.broker_time_basis.floor(now, anchor, tf.duration)
    target = self.config.history_bars
    # WorkerConfig already bounds the target to 220..2000. Calendar closures must
    # not count as bars, but unavailable history must not trigger an unbounded scan.
    slots = target
    while True:
        start = self.adapter.broker_time_basis.advance(end, -slots * tf.duration, grid=tf.duration)
        self.scan_progress(symbol, "HISTORY_REQUEST", tf)
        HistorySynchronizer(self.adapter, self.history).sync(
            symbol, tf, start, end, retry_incomplete=False
        )
        self.scan_progress(symbol, "HISTORY_RECEIVED", tf)
        between()
        self.scan_progress(symbol, "READING_HISTORY", tf)
        data = read_series(
            self.history,
            self.adapter.identity.account_ref,
            symbol,
            tf,
            self.clock(),
            window=(start, end),
            quality=HistoryQuality(
                policy_sha256=self.adapter.history_policy_digest(),
                schedule=self.adapter._schedule(self.adapter.mapping(symbol)),
                anchor=anchor,
                time_basis=self.adapter.broker_time_basis,
                # Revalidation bounds calendar span as well as row count.
                max_bars=slots + 2,
            ),
        )
        if (data is not None and len(data.candles) >= target) or slots >= 2000:
            return data, start, end, slots
        slots = min(2000, slots * 2)


def collect_analysis(
    self: AnalysisHost, symbol: Symbol, now: datetime, between: Callable[[], None] = lambda: None
) -> tuple[MarketOutlook, FundamentalBundle]:
    series = []
    for tf in FRAMES:
        data, start, end, slots = collect_history_window(self, symbol, tf, now, between)
        self.state.status(
            "history_input:" + symbol.value + ":" + tf.value,
            self.clock(),
            json.dumps(
                {
                    "window_start": start.isoformat(),
                    "window_end": end.isoformat(),
                    "candles": len(data.candles) if data else 0,
                    "target_candles": self.config.history_bars,
                    "calendar_slots": slots,
                    "lookback_limit_reached": slots == 2000,
                    "target_reached": bool(data and len(data.candles) >= self.config.history_bars),
                    "completeness": data.completeness.value if data else "UNAVAILABLE",
                    "issues": list(data.quality_issues) if data else ["history_unavailable"],
                    "missing_opens": len(data.missing_opens) if data else 0,
                    "missing_open_examples": [t.isoformat() for t in data.missing_opens[:8]]
                    if data
                    else [],
                }
            ),
        )
        if data:
            series.append(data)
            self.report_series[(symbol, tf)] = data
    fundamentals = FundamentalBundle.model_validate_json(
        self.config.fundamentals.read_text(encoding="utf-8")
    )
    now = self.clock()
    if self.calendar_source:
        calendar = self.calendar_source.collect(symbol, now)
        fundamentals = merge_bundles(fundamentals, calendar)
        calendar_ready = any(
            f.available and f.coverage_start <= now and f.coverage_end >= now + timedelta(hours=24)
            for f in calendar.feeds
        )
        self.ops.health(
            "economic_calendar:" + symbol.value,
            "OK" if calendar_ready else "BLOCKED",
            "SOURCE_OBSERVATION_AVAILABLE" if calendar_ready else "CALENDAR_UNAVAILABLE",
            now,
            ttl=1000,
        )
    self.scan_progress(symbol, "ANALYZING")
    context = self.analysis.analyze(symbol, tuple(series), now, fundamentals)
    self.ops.health(
        "analysis:" + symbol.value,
        "OK" if context.ready else "BLOCKED",
        "INPUTS_VALID" if context.ready else "ANALYSIS_INPUTS_UNAVAILABLE",
        now,
        ttl=1000,
    )
    self.state.status("context:" + symbol.value, now, context.model_dump_json())
    return context, fundamentals
