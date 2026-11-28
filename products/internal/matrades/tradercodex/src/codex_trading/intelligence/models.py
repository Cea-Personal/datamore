from datetime import datetime, timedelta
from enum import StrEnum
from typing import Literal, Self

from pydantic import Field, model_validator

from codex_trading.models import Digest, Model, Provenance, Symbol, Text, UtcTime
from codex_trading.mt5.schemas import Candle, Completeness, Timeframe


class Regime(StrEnum):
    BULLISH = "BULLISH_TRENDING"
    BEARISH = "BEARISH_TRENDING"
    RANGING = "RANGING"
    COMPRESSION = "VOLATILITY_COMPRESSION"
    EXPANSION = "HIGH_VOLATILITY_EXPANSION"
    UNKNOWN = "UNCERTAIN_UNKNOWN"


class Direction(StrEnum):
    BULLISH = "BULLISH"
    BEARISH = "BEARISH"
    UNKNOWN = "UNKNOWN"


class BarSeries(Model):
    symbol: Symbol
    timeframe: Timeframe
    candles: tuple[Candle, ...]
    source: Provenance
    completeness: Completeness
    quality_issues: tuple[Text, ...] = ()
    missing_opens: tuple[UtcTime, ...] = ()
    # Optional event-time availability, e.g. recorded feed latency. Default = candle close.
    available_at: tuple[UtcTime, ...] = ()
    coverage_start: UtcTime | None = None
    coverage_end: UtcTime | None = None

    @model_validator(mode="after")
    def consistent(self) -> Self:
        stamps = [item.time for item in self.candles]
        if (self.coverage_start is None) != (self.coverage_end is None):
            raise ValueError("coverage needs both endpoints")
        if (
            self.coverage_start is not None
            and self.coverage_end is not None
            and (
                self.coverage_start >= self.coverage_end
                or any(not self.coverage_start <= c.time < self.coverage_end for c in self.candles)
            )
        ):
            raise ValueError("invalid historical coverage")
        if stamps != sorted(set(stamps)):
            raise ValueError("unique ordered bars required")
        if self.available_at and len(self.available_at) != len(stamps):
            raise ValueError("one availability timestamp required per candle")
        if self.available_at and list(self.available_at) != sorted(self.available_at):
            raise ValueError("out-of-order feed availability requires reconciliation")
        if any(
            stamp < item.end_time(self.timeframe)
            for item, stamp in zip(self.candles, self.available_at, strict=False)
        ):
            raise ValueError("a closed bar cannot be available before close")
        return self


class SessionDefinition(Model):
    name: Text
    timezone: Text
    start_hour: int = Field(ge=0, lt=24)
    end_hour: int = Field(gt=0, le=24)

    @model_validator(mode="after")
    def valid(self) -> Self:
        from zoneinfo import ZoneInfo

        ZoneInfo(self.timezone)
        if self.end_hour <= self.start_hour:
            raise ValueError("split overnight analytical sessions")
        return self


class IntelligencePolicy(Model):
    pivot_left: int = Field(default=2, ge=1, le=10)
    pivot_right: int = Field(default=2, ge=1, le=10)
    adx_trend: float = Field(default=25, gt=0, le=100)
    adx_range: float = Field(default=20, gt=0, le=100)
    compression_ratio: float = Field(default=0.75, gt=0, lt=1)
    expansion_ratio: float = Field(default=1.5, gt=1)
    equal_level_atr: float = Field(default=0.1, gt=0, le=1)
    zone_atr: float = Field(default=0.15, gt=0, le=2)
    displacement_atr: float = Field(default=1.5, gt=0, le=10)
    body_fraction: float = Field(default=0.65, gt=0, le=1)
    range_bars: int = Field(default=20, ge=5, le=100)
    level_lifetime_bars: int = Field(default=100, ge=1, le=1000)
    max_age_bars: float = Field(default=1.5, ge=1, le=5)
    validity_minutes: int = Field(default=15, ge=1, le=1440)
    event_window_minutes: int = Field(default=30, ge=0, le=240)
    real_volume_verified: bool = False
    trusted_source_hosts: tuple[Text, ...] = (
        "ecb.europa.eu",
        "federalreserve.gov",
        "bls.gov",
        "bea.gov",
        "treasury.gov",
        "ec.europa.eu",
        "sec.gov",
        "cftc.gov",
        "reuters.com",
    )
    sessions: tuple[SessionDefinition, ...] = (
        SessionDefinition(name="ASIAN", timezone="Asia/Tokyo", start_hour=9, end_hour=18),
        SessionDefinition(name="LONDON", timezone="Europe/London", start_hour=8, end_hour=17),
        SessionDefinition(name="NEW_YORK", timezone="America/New_York", start_hour=8, end_hour=17),
    )

    @model_validator(mode="after")
    def boundaries(self) -> Self:
        if self.adx_range >= self.adx_trend:
            raise ValueError("range ADX must be below trending ADX")
        if len({item.name for item in self.sessions}) != len(self.sessions):
            raise ValueError("unique session names required")
        return self


class Swing(Model):
    swing_id: Digest
    kind: str
    price: float = Field(gt=0)
    formed_at: UtcTime
    confirmed_at: UtcTime
    classification: str


class StructureEvent(Model):
    event_id: Digest
    kind: str
    direction: Direction
    level_id: Digest
    price: float = Field(gt=0)
    confirmed_at: UtcTime
    bar_low: float | None = Field(default=None, gt=0)
    bar_high: float | None = Field(default=None, gt=0)
    interpretation: str = "Objective price pattern; inferred liquidity is not verified orders"

    @model_validator(mode="after")
    def candle_extent(self) -> Self:
        if (self.bar_low is None) != (self.bar_high is None) or (
            self.bar_low is not None and self.bar_high is not None and self.bar_low > self.bar_high
        ):
            raise ValueError("event candle needs paired, ordered extremes")
        return self


class KeyLevel(Model):
    level_id: Digest
    symbol: Symbol
    level_type: Text
    timeframe: Timeframe
    low: float = Field(gt=0)
    high: float = Field(gt=0)
    formed_at: UtcTime
    confirmed_at: UtcTime
    expires_at: UtcTime
    status: str = "ACTIVE"
    invalidation_rule: Text
    expiration_rule: Text
    source_ids: tuple[Digest, ...]

    @model_validator(mode="after")
    def geometry(self) -> Self:
        if self.low > self.high or self.formed_at > self.confirmed_at:
            raise ValueError("invalid zone geometry or confirmation")
        if self.expires_at <= self.confirmed_at:
            raise ValueError("level lifetime required")
        if self.status not in {"ACTIVE", "INVALIDATED", "EXPIRED"}:
            raise ValueError("unknown level status")
        return self


class FrameAnalysis(Model):
    symbol: Symbol
    timeframe: Timeframe
    as_of: UtcTime
    last_closed_at: UtcTime | None
    valid_until: UtcTime
    ready: bool
    direction: Direction
    regime: Regime
    volatility: str
    features: dict[str, float | None]
    swings: tuple[Swing, ...]
    events: tuple[StructureEvent, ...]
    levels: tuple[KeyLevel, ...]
    issues: tuple[str, ...]
    used_candles_sha256: Digest
    source: Provenance
    confidence: str = "RULE_BASED_OBSERVATION_NOT_WIN_PROBABILITY"

    @model_validator(mode="after")
    def causal(self) -> Self:
        if self.valid_until <= self.as_of or (
            self.last_closed_at is not None and self.last_closed_at > self.as_of
        ):
            raise ValueError("invalid frame timing")
        confirmed = [
            *(item.confirmed_at for item in self.swings),
            *(item.confirmed_at for item in self.events),
            *(item.confirmed_at for item in self.levels),
        ]
        if any(stamp > self.as_of for stamp in confirmed):
            raise ValueError("future observations are unavailable")
        return self


class FactCategory(StrEnum):
    CALENDAR = "ECONOMIC_CALENDAR"
    CENTRAL_BANK = "CENTRAL_BANK"
    INFLATION = "INFLATION"
    EMPLOYMENT = "EMPLOYMENT"
    RATES = "INTEREST_RATES"
    YIELDS = "TREASURY_YIELDS"
    FX = "USD_EUR"
    GEOPOLITICAL = "GEOPOLITICAL"
    NEWS = "MARKET_NEWS"
    CRYPTO = "CRYPTO"
    SENTIMENT = "RISK_SENTIMENT"


class FundamentalFact(Model):
    fact_id: Text
    revision: int = Field(default=1, ge=1)
    category: FactCategory
    symbols: tuple[Symbol, ...] = Field(min_length=1)
    statement: Text
    source: Provenance
    source_url: str = Field(pattern=r"^https://[^\s]+$")
    event_at: UtcTime | None = None
    event_until: UtcTime | None = None
    time_precision: Literal["EXACT", "DAY", "UNKNOWN"] = "EXACT"
    impact: str = "UNKNOWN"
    confirmed: bool
    valid_until: UtcTime
    publication_precision: Literal["EXACT", "INTERVAL"] = "EXACT"
    publication_until: UtcTime | None = None

    @model_validator(mode="after")
    def timing(self) -> Self:
        from urllib.parse import urlsplit

        url = urlsplit(self.source_url)
        if url.username or url.password or url.query or url.fragment:
            raise ValueError("public credential-free source URL required")
        if self.valid_until <= self.source.received_at:
            raise ValueError("fact validity must follow availability")
        if self.publication_precision == "INTERVAL" and (
            self.publication_until is None
            or not self.source.observed_at < self.publication_until <= self.source.received_at
        ):
            raise ValueError("publication uncertainty must be bounded before receipt")
        if self.event_until is not None and (
            self.event_at is None or self.event_until <= self.event_at
        ):
            raise ValueError("invalid event uncertainty interval")
        if self.time_precision != "EXACT" and self.event_until is None:
            raise ValueError("uncertain event time requires an interval")
        if self.impact not in {"HIGH", "MEDIUM", "LOW", "UNKNOWN"}:
            raise ValueError("unknown impact")
        return self


class FeedStatus(Model):
    provider: Text
    categories: tuple[FactCategory, ...] = Field(min_length=1)
    symbols: tuple[Symbol, ...] = Field(min_length=1)
    checked_at: UtcTime
    valid_until: UtcTime
    coverage_start: UtcTime
    coverage_end: UtcTime
    available: bool
    reference: Text
    coverage_kind: Literal["SCHEDULE", "OBSERVATION"] = "SCHEDULE"

    @model_validator(mode="after")
    def valid(self) -> Self:
        if self.checked_at >= self.valid_until or (
            self.coverage_start > self.coverage_end
            or (self.coverage_kind == "SCHEDULE" and self.coverage_start == self.coverage_end)
        ):
            raise ValueError("invalid coverage/status interval")
        return self


class FundamentalBundle(Model):
    schema_version: int = Field(default=1, ge=1, le=1)
    facts: tuple[FundamentalFact, ...] = ()
    feeds: tuple[FeedStatus, ...] = ()


class FundamentalContext(Model):
    as_of: UtcTime
    valid_until: UtcTime
    symbol: Symbol
    facts: tuple[FundamentalFact, ...]
    interpretations: tuple[str, ...]
    missing_categories: tuple[FactCategory, ...]
    conflicting_fact_ids: tuple[str, ...]
    issues: tuple[str, ...] = ()
    event_risk: str
    ready: bool


class Scenario(Model):
    direction: Direction
    thesis: Text
    confirmation: tuple[Text, ...]
    invalidation: tuple[Text, ...]
    expires_at: UtcTime
    level_ids: tuple[Digest, ...]
    executable: bool = False

    @model_validator(mode="after")
    def no_execution(self) -> Self:
        if self.executable:
            raise ValueError("market outlooks never authorize execution")
        return self


class MarketOutlook(Model):
    schema_version: int = Field(default=1, ge=1, le=1)
    report_id: Digest
    symbol: Symbol
    as_of: UtcTime
    valid_until: UtcTime
    replay: bool
    policy_sha256: Digest
    frames: tuple[FrameAnalysis, ...]
    fundamentals: FundamentalContext
    regime: Regime
    higher_timeframe_direction: Direction
    significant_levels: tuple[KeyLevel, ...]
    liquidity_zones: tuple[KeyLevel, ...]
    scenarios: tuple[Scenario, ...]
    no_trade_reasons: tuple[str, ...]
    ready: bool
    assumptions: tuple[str, ...]

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if self.valid_until <= self.as_of:
            raise ValueError("outlook needs positive validity")
        if self.fundamentals.symbol != self.symbol or self.fundamentals.as_of != self.as_of:
            raise ValueError("fundamental context does not match outlook")
        if any(
            frame.symbol != self.symbol
            or frame.as_of != self.as_of
            or (frame.timeframe in REQUIRED_TIMEFRAMES and frame.valid_until < self.valid_until)
            for frame in self.frames
        ):
            raise ValueError("inconsistent multi-timeframe cutoff or validity")
        if self.ready and (
            self.no_trade_reasons
            or not self.fundamentals.ready
            or any(
                not frame.ready for frame in self.frames if frame.timeframe in REQUIRED_TIMEFRAMES
            )
            or not set(REQUIRED_TIMEFRAMES) <= {frame.timeframe for frame in self.frames}
        ):
            raise ValueError("unavailable evidence cannot claim readiness")
        return self


REQUIRED_TIMEFRAMES = (Timeframe.D1, Timeframe.H4, Timeframe.H1, Timeframe.M15)
OBSERVED_TIMEFRAMES = (*REQUIRED_TIMEFRAMES, Timeframe.M5)


def duration_validity(as_of: datetime, policy: IntelligencePolicy) -> datetime:
    return as_of + timedelta(minutes=policy.validity_minutes)
