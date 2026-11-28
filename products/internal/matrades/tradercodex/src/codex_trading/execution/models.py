from decimal import Decimal
from enum import StrEnum
from typing import Literal, Self

from pydantic import Field, model_validator

from codex_trading.models import Digest, ExecutionMode, Model, Text, UtcTime
from codex_trading.portfolio.models import RiskDecision
from codex_trading.strategies.models import StrategySpec


class OrderState(StrEnum):
    CREATED = "CREATED"
    VALIDATED = "VALIDATED"
    SUBMITTING = "SUBMITTING"
    ACCEPTED = "ACCEPTED"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    FILLED = "FILLED"
    REJECTED = "REJECTED"
    UNKNOWN = "UNKNOWN"
    CANCELLED = "CANCELLED"
    CLOSED = "CLOSED"


class ExecutionPolicy(Model):
    mode: ExecutionMode = ExecutionMode.PAPER
    demo_enabled: bool = False
    account_ref: Digest | None = None
    server_ref: Digest | None = None
    magic: int = Field(default=7306001, gt=0, le=2147483647)
    deviation_points: int = Field(default=5, ge=0, le=50)
    lease_seconds: int = Field(default=30, ge=10, le=120)
    max_quote_age_seconds: int = Field(default=3, ge=1, le=5)

    @model_validator(mode="after")
    def safe(self) -> Self:
        if self.mode == ExecutionMode.LIVE:
            raise ValueError("LIVE execution is not implemented")
        if self.mode == ExecutionMode.DEMO and (
            not self.demo_enabled or not self.account_ref or not self.server_ref
        ):
            raise ValueError("DEMO needs explicit opt-in and pinned identity")
        return self


class OrderRequest(Model):
    action: Literal["ENTRY", "STOP", "CLOSE", "CANCEL"] = "ENTRY"
    broker_symbol: Text
    side: int = Field(ge=0, le=1)
    order_type: Literal["MARKET", "LIMIT", "STOP", "STOP_LIMIT"] = "MARKET"
    volume: Decimal = Field(gt=0)
    price: Decimal = Field(gt=0)
    stop: Decimal = Field(gt=0)
    target: Decimal = Field(gt=0)
    stop_limit: Decimal | None = Field(default=None, gt=0)
    expires_at: UtcTime
    token: str = Field(pattern=r"^ct[0-9a-f]{20}$")
    intent_token: str | None = Field(default=None, pattern=r"^ct[0-9a-f]{20}$")
    ticket: int | None = Field(default=None, gt=0)
    filling: Literal["FOK", "IOC", "RETURN"] = "FOK"
    deviation_points: int = Field(ge=0, le=50)


class BrokerResult(Model):
    status: Literal["ACCEPTED", "FILLED", "PARTIALLY_FILLED", "REJECTED", "UNKNOWN"]
    order_ticket: int | None = Field(default=None, gt=0)
    deal_ticket: int | None = Field(default=None, gt=0)
    volume: Decimal = Field(default=Decimal(0), ge=0)
    price: Decimal = Field(default=Decimal(0), ge=0)
    code: int | None = None


class OrderRecord(Model):
    signal_id: Digest
    account_ref: Digest
    state: OrderState
    created_at: UtcTime
    updated_at: UtcTime
    risk: RiskDecision
    strategy: StrategySpec
    request: OrderRequest
    broker_result: BrokerResult | None = None
    position_ticket: int | None = None
    position_identifier: int | None = None
    filled_volume: Decimal = Field(default=Decimal(0), ge=0)
    remaining_volume: Decimal = Field(default=Decimal(0), ge=0)
    entry_price: Decimal | None = None
    current_stop: Decimal | None = None
    partial_taken: bool = False
    realized_pnl: Decimal = Decimal(0)
    last_management_bar: UtcTime | None = None
    blocked: bool = False


class ManagementObservation(Model):
    observed_at: UtcTime
    closed_at: UtcTime
    close: Decimal = Field(gt=0)
    atr: Decimal = Field(gt=0)
    invalidated: bool
