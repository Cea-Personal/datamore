from datetime import datetime, timedelta
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Self

from pydantic import Field, SecretStr, model_validator

from codex_trading.models import (
    Digest,
    Model,
    NonnegativeMoney,
    PositiveMoney,
    Symbol,
    Text,
    UtcTime,
)

Finite = Annotated[Decimal, Field(allow_inf_nan=False)]
Count = Annotated[int, Field(ge=0)]


class Timeframe(StrEnum):
    M1 = "M1"
    M5 = "M5"
    M15 = "M15"
    M30 = "M30"
    H1 = "H1"
    H4 = "H4"
    D1 = "D1"
    W1 = "W1"

    @property
    def duration(self) -> timedelta:
        return timedelta(
            minutes={
                self.M1: 1,
                self.M5: 5,
                self.M15: 15,
                self.M30: 30,
                self.H1: 60,
                self.H4: 240,
                self.D1: 1440,
                self.W1: 10080,
            }[self]
        )

    @property
    def sdk_value(self) -> int:
        return {
            self.M1: 1,
            self.M5: 5,
            self.M15: 15,
            self.M30: 30,
            self.H1: 16385,
            self.H4: 16388,
            self.D1: 16408,
            self.W1: 32769,
        }[self]


class AccountTradeMode(StrEnum):
    DEMO = "DEMO"
    CONTEST = "CONTEST"
    REAL = "REAL"
    UNKNOWN = "UNKNOWN"


class BrokerIdentity(Model):
    broker: Text
    account_ref: Digest
    server_ref: Digest
    login: SecretStr | None = Field(default=None, exclude=True, repr=False)
    server: SecretStr | None = Field(default=None, exclude=True, repr=False)


class AccountSnapshot(Model):
    identity: BrokerIdentity
    observed_at: UtcTime
    trade_mode: AccountTradeMode
    # Preserve broker labels (including cent-account labels) without assuming ISO FX support.
    currency: Text
    balance: Finite
    equity: Finite
    free_margin: Finite
    used_margin: NonnegativeMoney
    margin_level: NonnegativeMoney | None
    leverage: Count
    trade_allowed: bool
    expert_trading_allowed: bool


class ConnectionHealth(Model):
    checked_at: UtcTime
    terminal_connected: bool
    broker_connected: bool
    identity_verified: bool
    terminal_build: Count | None = None
    error: str | None = None


class SymbolMapping(Model):
    symbol: Symbol
    broker_symbol: Text
    base_currency: Text
    profit_currency: Text


class TradingSpecification(Model):
    identity: BrokerIdentity
    mapping: SymbolMapping
    observed_at: UtcTime
    digits: Count
    point: PositiveMoney
    contract_size: PositiveMoney
    tick_size: PositiveMoney
    tick_value: NonnegativeMoney
    tick_value_profit: NonnegativeMoney
    tick_value_loss: NonnegativeMoney
    volume_min: PositiveMoney
    volume_max: PositiveMoney
    volume_step: PositiveMoney
    stops_level_points: Count
    freeze_level_points: Count
    spread_points: Count
    spread_floating: bool
    trade_mode: int
    order_mode_flags: Count
    supported_order_types: tuple[str, ...]
    filling_mode_flags: Count
    expiration_mode_flags: Count

    @model_validator(mode="after")
    def volume_range(self) -> Self:
        if self.volume_min > self.volume_max or self.volume_step > self.volume_max:
            raise ValueError("invalid volume constraints")
        return self


class Availability(StrEnum):
    OPEN = "OPEN"
    CLOSED = "CLOSED"
    UNKNOWN = "UNKNOWN"


class SessionStatus(Model):
    symbol: Symbol
    observed_at: UtcTime
    availability: Availability
    schedule_reference: str | None
    reason: Text


class BrokerTick(Model):
    identity: BrokerIdentity
    symbol: Symbol
    broker_symbol: Text
    time: UtcTime
    received_at: UtcTime
    bid: NonnegativeMoney
    ask: NonnegativeMoney
    last: NonnegativeMoney
    volume: NonnegativeMoney
    volume_real: NonnegativeMoney | None
    flags: Count
    # Historical trade-only ticks may have absent bid/ask. Current quotes require both > 0.


class BrokerQuote(Model):
    tick: BrokerTick
    broker_spread_points: Count
    calculated_spread: NonnegativeMoney
    spread_bps: NonnegativeMoney
    session: SessionStatus


class Candle(Model):
    time: UtcTime
    open: PositiveMoney
    high: PositiveMoney
    low: PositiveMoney
    close: PositiveMoney
    tick_volume: Count
    real_volume: Count | None
    spread_points: Count
    closed_at: UtcTime | None = None

    def end_time(self, timeframe: Timeframe) -> datetime:
        return self.closed_at or self.time + timeframe.duration

    @model_validator(mode="after")
    def geometry(self) -> Self:
        if self.closed_at is not None and self.closed_at <= self.time:
            raise ValueError("candle must close after opening")
        if self.high < max(self.open, self.close, self.low) or self.low > min(
            self.open,
            self.close,
            self.high,
        ):
            raise ValueError("invalid OHLC geometry")
        return self


class Completeness(StrEnum):
    COMPLETE = "COMPLETE"
    INCOMPLETE = "INCOMPLETE"
    UNKNOWN = "UNKNOWN"


class CandleBatch(Model):
    identity: BrokerIdentity
    mapping: SymbolMapping
    timeframe: Timeframe
    requested_start: UtcTime
    requested_end: UtcTime
    collected_at: UtcTime
    candles: tuple[Candle, ...]
    raw_sha256: Digest
    completeness: Completeness
    missing_opens: tuple[UtcTime, ...] = ()
    excluded_incomplete: Count = 0
    issues: tuple[str, ...] = ()

    @model_validator(mode="after")
    def historical_bounds(self) -> Self:
        require_interval(self.requested_start, self.requested_end)
        if self.requested_end > self.collected_at:
            raise ValueError("future interval cannot be historical coverage")
        stamps = [item.time for item in self.candles]
        if stamps != sorted(set(stamps)) or any(
            not self.requested_start <= candle.time < self.requested_end
            or candle.end_time(self.timeframe) > self.requested_end
            for candle in self.candles
        ):
            raise ValueError(
                "historical candles must be unique, ordered and closed within interval"
            )
        if self.completeness == Completeness.COMPLETE and (
            self.missing_opens or self.excluded_incomplete
        ):
            raise ValueError("incomplete data cannot claim complete coverage")
        return self


class Position(Model):
    comment: str = Field(default="", max_length=1024)
    identity: BrokerIdentity
    observed_at: UtcTime
    ticket: Count
    identifier: Count
    broker_symbol: Text
    symbol: Symbol | None
    side: int
    opened_at: UtcTime
    updated_at: UtcTime
    volume: PositiveMoney
    price_open: NonnegativeMoney
    price_current: NonnegativeMoney
    stop_loss: NonnegativeMoney | None
    take_profit: NonnegativeMoney | None
    profit: Finite
    swap: Finite
    magic: int


class Order(Model):
    comment: str = Field(default="", max_length=1024)
    identity: BrokerIdentity
    observed_at: UtcTime
    ticket: Count
    broker_symbol: Text
    symbol: Symbol | None
    order_type: int
    state: int
    setup_at: UtcTime
    done_at: UtcTime | None
    expires_at: UtcTime | None
    volume_initial: NonnegativeMoney
    volume_current: NonnegativeMoney
    price_open: NonnegativeMoney
    price_current: NonnegativeMoney
    stop_loss: NonnegativeMoney | None
    take_profit: NonnegativeMoney | None
    position_id: Count
    magic: int


class Deal(Model):
    comment: str = Field(default="", max_length=1024)
    identity: BrokerIdentity
    observed_at: UtcTime
    ticket: Count
    order_ticket: Count
    position_id: Count
    # Balance/credit deals can have an empty symbol and zero volume/price.
    broker_symbol: str
    symbol: Symbol | None
    deal_type: int
    entry: int
    time: UtcTime
    volume: NonnegativeMoney
    price: NonnegativeMoney
    profit: Finite
    commission: Finite
    swap: Finite
    fee: Finite
    magic: int


def require_interval(start: datetime, end: datetime) -> None:
    if start.tzinfo is None or end.tzinfo is None or start >= end:
        raise ValueError("aware increasing interval required")
