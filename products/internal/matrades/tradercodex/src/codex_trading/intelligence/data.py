"""Reuse Stage 1 verified Parquet generations; never connects or substitutes current prices."""

import hashlib
from dataclasses import dataclass
from datetime import datetime

from codex_trading.intelligence.models import BarSeries
from codex_trading.models import Provenance, Symbol, as_utc
from codex_trading.mt5.history import HistoryStore, uncovered_intervals
from codex_trading.mt5.quality import candle_quality
from codex_trading.mt5.schemas import Candle, Completeness, Timeframe, require_interval
from codex_trading.mt5.sessions import VerifiedSchedule
from codex_trading.mt5.timebase import BrokerTimeBasis


@dataclass(frozen=True)
class HistoryQuality:
    """Current operator evidence used to validate a bounded historical input window."""

    policy_sha256: str
    schedule: VerifiedSchedule | None
    anchor: datetime | None
    time_basis: BrokerTimeBasis
    max_bars: int = 2002


def read_series(
    store: HistoryStore,
    account_ref: str,
    symbol: Symbol,
    timeframe: Timeframe,
    as_of: datetime,
    *,
    replay: bool = False,
    window: tuple[datetime, datetime] | None = None,
    quality: HistoryQuality | None = None,
) -> BarSeries | None:
    as_of = as_utc(as_of)
    if window is not None:
        window = (as_utc(window[0]), as_utc(window[1]))
        require_interval(*window)
        if window[1] > as_of:
            raise ValueError("historical analysis window must end at or before its cutoff")
    if quality is not None and window is None:
        raise ValueError("explicit analysis window required for revalidation")
    manifests = [
        m
        for m in store.manifests(
            account_ref,
            symbol,
            timeframe,
            window=window,
            as_of=None if replay else as_of,
            policy=quality.policy_sha256 if quality else None,
            verify=False,
        )
        if (replay or m.collected_at <= as_of)
        and (window is None or m.interval_start < window[1] and m.interval_end > window[0])
        and (quality is None or m.policy_sha256 == quality.policy_sha256)
    ]
    if not manifests:
        return None
    if (
        len({m.mapping.broker_symbol for m in manifests}) != 1
        or len({m.server_ref for m in manifests}) != 1
    ):
        raise ValueError("mixed broker mappings/identities cannot be analyzed as one series")
    if (
        quality
        and quality.schedule
        and (
            quality.schedule.broker_symbol != manifests[0].mapping.broker_symbol
            or quality.schedule.server_ref != manifests[0].server_ref
        )
    ):
        raise ValueError("historical schedule identity does not match the stored series")
    rows: dict[datetime, Candle] = {}
    closes: dict[str, datetime] = {}
    for manifest in sorted(manifests, key=lambda m: (m.collected_at, m.parquet_file)):
        chunk = store.read(manifest)
        if chunk:
            closes[manifest.parquet_file] = chunk[-1].end_time(timeframe)
        for candle in chunk:
            if window is None or window[0] <= candle.time < window[1]:
                rows[candle.time] = candle
    candles = tuple(rows[key] for key in sorted(rows))
    if not candles:
        return None
    left = window[0] if window else min(m.interval_start for m in manifests)
    intervals = [
        (
            m.interval_start,
            closes[m.parquet_file]
            if m.excluded_incomplete and m.last_candle is not None
            else m.interval_end,
        )
        for m in manifests
    ]
    right = window[1] if window else max(end for _, end in intervals)
    holes = uncovered_intervals(left, right, intervals)
    complete = (
        Completeness.COMPLETE
        if all(
            m.completeness == Completeness.COMPLETE
            or (
                m.completeness == Completeness.INCOMPLETE
                and m.excluded_incomplete > 0
                and not m.missing_opens
                and set(m.issues) <= {"incomplete_candles_excluded"}
            )
            for m in manifests
        )
        and len({m.policy_sha256 for m in manifests}) == 1
        and not holes
        else Completeness.UNKNOWN
    )
    quality_issues: tuple[str, ...] = ()
    missing_opens: tuple[datetime, ...] = ()
    if quality and window:
        # Validate actual cached candles under the current, date-bounded broker
        # policy. Old chunk labels are not edited and cannot certify unknown dates.
        raw = [
            {
                "time": int(c.time.timestamp()),
                "open": c.open,
                "high": c.high,
                "low": c.low,
                "close": c.close,
                "tick_volume": c.tick_volume,
                "real_volume": c.real_volume,
                "spread": c.spread_points,
            }
            for c in candles
        ]
        candles, complete, missing_opens, _, quality_issues = candle_quality(
            raw,
            timeframe,
            left,
            right,
            as_of,
            quality.schedule,
            quality.anchor,
            quality.max_bars,
            time_basis=quality.time_basis,
        )
        if holes:
            complete = Completeness.UNKNOWN
            quality_issues += ("history_request_coverage_missing",)
        if not candles:
            return None
    digest = hashlib.sha256(
        ("[" + ",".join(c.model_dump_json() for c in candles) + "]").encode()
    ).hexdigest()
    collected = max(m.collected_at for m in manifests)
    source = Provenance(
        provider="MetaTrader5/Stage1/Parquet",
        dataset_id=account_ref,
        record_id=("validated-window:" + quality.policy_sha256 + ":" + digest)
        if quality
        else digest,
        observed_at=min(candles[-1].end_time(timeframe), collected),
        received_at=collected,
        sha256=digest,
    )
    return BarSeries(
        symbol=symbol,
        timeframe=timeframe,
        candles=candles,
        source=source,
        completeness=complete,
        quality_issues=quality_issues if complete != Completeness.COMPLETE else (),
        missing_opens=missing_opens,
        coverage_start=left,
        coverage_end=right,
    )
