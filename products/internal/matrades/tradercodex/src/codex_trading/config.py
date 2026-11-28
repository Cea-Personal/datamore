"""Explicit environment settings and operator-owned production manifests."""

import hashlib
import json
import tomllib
from decimal import Decimal
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from codex_trading.models import (
    Digest,
    ExecutionMode,
    Fraction,
    Model,
    PositiveMoney,
    StrategyDefinition,
    Symbol,
)
from codex_trading.mt5.policy import ReadOnlyPolicy


class StorageSettings(Model):
    sqlite_path: Path = Path("var/journal.sqlite3")
    parquet_root: Path = Path("var/market")


class RiskSettings(Model):
    max_trade_risk: Fraction = Decimal("0.0025")
    max_total_risk: Fraction = Decimal("0.01")
    max_daily_loss: Fraction = Decimal("0.02")
    max_drawdown: Fraction = Decimal("0.05")
    max_open_positions: int = Field(default=3, gt=0, strict=True)
    max_spread_bps: dict[Symbol, PositiveMoney] = Field(default_factory=dict)
    quote_max_age_seconds: int = Field(default=5, gt=0, strict=True)
    analysis_max_age_seconds: int = Field(default=300, gt=0, strict=True)
    portfolio_max_age_seconds: int = Field(default=5, gt=0, strict=True)

    @field_validator(
        "max_open_positions",
        "quote_max_age_seconds",
        "analysis_max_age_seconds",
        "portfolio_max_age_seconds",
        mode="before",
    )
    @classmethod
    def parse_environment_integer(cls, value: object) -> object:
        # Environment strings are allowed; booleans and fractional numbers remain invalid.
        if isinstance(value, str) and value.isascii() and value.isdecimal():
            return int(value)
        return value

    @model_validator(mode="after")
    def risk_order(self) -> Self:
        if self.max_trade_risk > self.max_total_risk:
            raise ValueError("per-trade risk must not exceed total risk")
        return self


class MT5Settings(Model):
    login: SecretStr | None = Field(default=None, exclude=True, repr=False)
    password: SecretStr | None = Field(default=None, exclude=True, repr=False)
    server: SecretStr | None = Field(default=None, exclude=True, repr=False)
    terminal_path: Path | None = Field(default=None, exclude=True, repr=False)
    read_only: ReadOnlyPolicy = Field(default_factory=ReadOnlyPolicy)


class TelegramSettings(Model):
    bot_token: SecretStr | None = Field(default=None, exclude=True, repr=False)
    chat_id: SecretStr | None = Field(default=None, exclude=True, repr=False)


class AIReadSettings(Model):
    signing_key: SecretStr | None = Field(default=None, exclude=True, repr=False)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="CODEX_TRADING_",
        env_nested_delimiter="__",
        env_ignore_empty=True,
        env_file=None,
        extra="forbid",
        frozen=True,
        validate_default=True,
        hide_input_in_errors=True,
        allow_inf_nan=False,
    )

    mode: ExecutionMode = ExecutionMode.PAPER
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    storage: StorageSettings = Field(default_factory=StorageSettings)
    risk: RiskSettings = Field(default_factory=RiskSettings)
    mt5: MT5Settings = Field(default_factory=MT5Settings, repr=False, exclude=True)
    telegram: TelegramSettings = Field(default_factory=TelegramSettings, repr=False, exclude=True)
    ai_read: AIReadSettings = Field(default_factory=AIReadSettings, repr=False, exclude=True)
    production_config: Path = Path("config/production.toml")
    research_root: Path = Path("research/output")

    @model_validator(mode="after")
    def foundation_boundaries(self) -> Self:
        if self.mode == ExecutionMode.LIVE:
            raise ValueError("LIVE is disabled in this stage")
        if self.production_config.resolve().is_relative_to(self.research_root.resolve()):
            raise ValueError("production configuration cannot come from research output")
        return self


class ProductionConfig(Model):
    schema_version: Literal[1] = 1
    strategies: tuple[StrategyDefinition, ...] = ()

    @model_validator(mode="after")
    def unique_strategies(self) -> Self:
        identities = [(item.strategy_id, item.version) for item in self.strategies]
        if len(identities) != len(set(identities)):
            raise ValueError("duplicate strategy identity")
        return self


def load_production_config(settings: Settings) -> ProductionConfig:
    # Revalidate at the filesystem boundary, including symlinks created after settings load.
    path = settings.production_config.resolve(strict=True)
    if path.is_relative_to(settings.research_root.resolve()):
        raise ValueError("production configuration cannot come from research output")
    with path.open("rb") as stream:
        return ProductionConfig.model_validate(tomllib.load(stream))


def configuration_payload(settings: Settings, production: ProductionConfig) -> str:
    return json.dumps(
        {
            "settings": settings.model_dump(mode="json"),
            "production": production.model_dump(mode="json"),
        },
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def configuration_digest(settings: Settings, production: ProductionConfig) -> Digest:
    return hashlib.sha256(configuration_payload(settings, production).encode()).hexdigest()
