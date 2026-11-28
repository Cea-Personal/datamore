from pathlib import Path
from typing import Self
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, field_validator, model_validator

from codex_trading.models import Model, PositiveMoney, Symbol, UtcTime
from codex_trading.mt5.schemas import Timeframe


class ReadOnlyPolicy(Model):
    retry_attempts: int = Field(default=3, ge=1, le=5)
    retry_delay_seconds: float = Field(default=0.25, ge=0, le=2)
    initialize_timeout_ms: int = Field(default=10000, ge=1000, le=60000)
    quote_max_age_seconds: float = Field(default=5, gt=0, le=300)
    clock_tolerance_seconds: float = Field(default=1, ge=0, le=5)
    broker_time_zone: str = "UTC"
    broker_time_reference: str | None = Field(default=None, min_length=1, max_length=500)
    max_spread_bps: dict[Symbol, PositiveMoney] = Field(default_factory=dict)
    symbol_overrides: dict[Symbol, str] = Field(default_factory=dict)
    schedule_file: Path | None = None
    # Explicit broker-verified fixed UTC candle grid. Never guess D1/W1/H4 alignment.
    bar_anchors: dict[Timeframe, UtcTime] = Field(default_factory=dict)
    max_bars_per_request: int = Field(default=10000, ge=1, le=100000)
    max_tick_interval_seconds: int = Field(default=3600, ge=1, le=86400)
    max_ticks_per_request: int = Field(default=250000, ge=1, le=1000000)

    @field_validator("broker_time_reference", mode="before")
    @classmethod
    def empty_time_reference(cls, value: object) -> object:
        return None if isinstance(value, str) and not value.strip() else value

    @field_validator("broker_time_zone")
    @classmethod
    def known_time_zone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("unknown broker timestamp timezone") from None
        return value

    @model_validator(mode="after")
    def referenced_time_basis(self) -> Self:
        if self.broker_time_zone != "UTC" and (
            not self.broker_time_reference or not self.broker_time_reference.strip()
        ):
            raise ValueError("broker-local timestamps require an operator evidence reference")
        return self

    @field_validator("symbol_overrides")
    @classmethod
    def unique_names(cls, value: dict[Symbol, str]) -> dict[Symbol, str]:
        if any(not name.strip() for name in value.values()) or len(set(value.values())) != len(
            value
        ):
            raise ValueError("symbol overrides must be nonempty and unique")
        return value
